"""Currencies and exchange-rates API (R-01-T08), under ``/api/v1/o/<org>/``.

- ``currencies`` — GET: the base currency (and whether it is locked, R-01-T06), the enabled
  currencies with their latest rate, and (``?all=1``) the ISO list to choose from;
  POST ``{"code"}``: turn a currency on (again); PATCH ``{"show_currency_code"}``: the document
  option "always show the currency code" (R-02-T09).
- ``currencies/<currency>`` — PATCH ``{"is_enabled"}``: turn it off or on (the rates are kept).
- ``currencies/base`` — POST ``{"code"}``: change the base currency (refused after the first
  posting, with the reason).
- ``exchange-rates`` — GET ``?currency=USD&to=CAD&date_from=&date_to=``: the day-by-day history
  for the chart — the feed rate and the organisation's override per day; POST
  ``{"currency", "to", "date", "rate", "reason"}``: a manual override (R-01-T05).
- ``exchange-rates/<id>`` — DELETE ``{"reason"}``: withdraw an override.
- ``exchange-rates/resolve`` — GET ``?currency=USD&date=2026-11-03&to=CAD``: the rate a document
  of that date uses, its source and the header label (R-01-T04, used by R-01-T10).
- ``fx-revaluations`` (R-02-T07): ``numo9.currencies.revaluation_api``.

Reads need ``accounting.currencies.view`` and the ``accounting.multi_currency.read`` feature;
changes ``accounting.currencies.manage`` and ``accounting.multi_currency.write`` (gap-11: part of
the Accounting product).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.validators import normalise_currency, validate_currency
from numo9.documents.formatting import format_date
from numo9.orgsettings.locks import local_date
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .base import base_currency_locked, change_base_currency, first_posting
from .models import BANK_OF_CANADA, Currency, ExchangeRate, FeedRate, OrgCurrency, RateSource
from .overrides import remove_manual_rate, set_manual_rate
from .permissions import CURRENCIES_MANAGE, CURRENCIES_VIEW
from .providers import PROVIDERS
from .rates import CAD, RateMissing, ResolvedRate, base_currency, quantize_rate, resolve_rate

READ = "accounting.multi_currency.read"
WRITE = "accounting.multi_currency.write"
#: Longest history a chart asks for at once.
MAX_HISTORY_DAYS = 400
DEFAULT_HISTORY_DAYS = 90


def _refused(error: DjangoValidationError, code: int = status.HTTP_400_BAD_REQUEST) -> Response:
    detail: dict[str, Any] = {}
    codes: list[str] = []
    if hasattr(error, "error_dict"):
        for field, problems in error.error_dict.items():
            detail[field] = [
                str(p.message % p.params) if p.params else str(p.message) for p in problems
            ]
            codes += [p.code or "invalid" for p in problems]
    else:
        detail["detail"] = [str(m) for m in error.messages]
        codes.append(getattr(error, "code", None) or "invalid")
    return Response({"code": codes[0] if codes else "invalid", **detail}, status=code)


def _today() -> dt.date:
    organisation = current_org()
    return local_date(organisation, timezone.now()) if organisation else timezone.localdate()


def _day(value: str | None, field: str, default: dt.date | None = None) -> dt.date:
    if not value:
        if default is None:
            raise serializers.ValidationError({field: [_("This field is required.")]})
        return default
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise serializers.ValidationError({field: [_("Use the date format YYYY-MM-DD.")]}) from None


def _code(value: str | None, field: str = "currency") -> str:
    code = normalise_currency(value or "")
    try:
        validate_currency(code)
    except DjangoValidationError as error:
        raise serializers.ValidationError({field: error.messages}) from None
    return code


def _rate_text(value: Decimal) -> str:
    return f"{value.normalize():f}"


def provider_label(key: str) -> str:
    factory = PROVIDERS.get(key)
    return str(factory().label) if factory else key


def rate_label(resolved: ResolvedRate) -> str:
    """ "1 USD = 1.3684 CAD (Bank of Canada, 3 Nov 2026)" — the document header text."""
    if resolved.source == "feed":
        where = provider_label(resolved.provider)
    elif resolved.source == "manual":
        where = _("entered rate")
    elif resolved.source == "import":
        where = _("imported rate")
    else:
        where = ""
    day = format_date(resolved.rate_date)
    if resolved.is_fallback:
        detail = _("%(source)s, %(date)s — prior business day") % {"source": where, "date": day}
    else:
        detail = _("%(source)s, %(date)s") % {"source": where, "date": day}
    return _("1 %(from)s = %(rate)s %(to)s (%(detail)s)") % {
        "from": resolved.from_currency,
        "rate": _rate_text(resolved.rate),
        "to": resolved.to_currency,
        "detail": detail,
    }


def resolved_row(resolved: ResolvedRate) -> dict[str, Any]:
    return {**resolved.as_dict(), "rate": _rate_text(resolved.rate), "label": rate_label(resolved)}


def currency_row(currency: Currency) -> dict[str, Any]:
    return {
        "code": currency.code,
        "name": currency.display_name,
        "decimals": currency.minor_units,
    }


def org_currency_row(
    row: OrgCurrency, names: dict[str, Currency], today: dt.date
) -> dict[str, Any]:
    organisation = row.organisation
    try:
        latest: dict[str, Any] | None = resolved_row(
            resolve_rate(organisation, row.currency, today)
        )
    except RateMissing:
        latest = None
    known = names.get(row.currency)
    return {
        "code": row.currency,
        "name": known.display_name if known else row.currency,
        "decimals": known.minor_units if known else 2,
        "is_enabled": row.is_enabled,
        "latest_rate": latest,
    }


def exchange_rate_row(row: ExchangeRate) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "date": row.date.isoformat(),
        "from": row.from_currency,
        "to": row.to_currency,
        "rate": _rate_text(row.rate),
        "source": row.source,
        "reason": row.reason,
        "created_at": row.created_at,
    }


def _settings_payload() -> dict[str, Any]:
    organisation = current_org()
    entry = first_posting(organisation)
    from numo9.orgsettings.service import get_settings

    return {
        "base_currency": base_currency(organisation),
        "base_locked": entry is not None,
        "first_posting_date": entry.date.isoformat() if entry is not None else None,
        # R-02-T09: the document option "always show the currency code"
        "show_currency_code": get_settings(organisation).documents_show_currency_code,
    }


def _org_currency(code: str) -> OrgCurrency:
    row: OrgCurrency | None = OrgCurrency.objects.filter(
        deleted_at__isnull=True, currency=code.upper()
    ).first()
    if row is None:
        raise NotFound(_("That currency isn't turned on for this organisation."))
    return row


class CurrencyCodeSerializer(serializers.Serializer[Any]):
    code = serializers.CharField(max_length=3)


class CurrencyPatchSerializer(serializers.Serializer[Any]):
    is_enabled = serializers.BooleanField()


class DocumentOptionsSerializer(serializers.Serializer[Any]):
    show_currency_code = serializers.BooleanField()


class CurrencyListView(APIView):
    queryset = OrgCurrency._base_manager.none()

    @requires_permission(CURRENCIES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="currencies_list", responses={200: dict})
    def get(self, request: Request, org: Any) -> Response:
        names = {c.code: c for c in Currency.objects.filter(is_active=True)}
        today = _today()
        rows = [
            org_currency_row(row, names, today)
            for row in OrgCurrency.objects.filter(deleted_at__isnull=True).select_related(
                "organisation"
            )
        ]
        payload: dict[str, Any] = {**_settings_payload(), "results": rows}
        if request.query_params.get("all") == "1":
            payload["available"] = [currency_row(c) for c in names.values()]
        return Response(payload)

    @requires_permission(CURRENCIES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="currencies_enable", request=CurrencyCodeSerializer, responses={201: dict}
    )
    def post(self, request: Request, org: Any) -> Response:
        data = CurrencyCodeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        code = _code(data.validated_data["code"], "code")
        organisation = current_org()
        row: OrgCurrency | None = OrgCurrency.objects.filter(
            deleted_at__isnull=True, currency=code
        ).first()
        if row is None:
            row = OrgCurrency(organisation=organisation, currency=code, created_by=_user(request))
        row.is_enabled = True
        try:
            row.full_clean(exclude=["organisation", "created_by", "public_id"])
            row.save()
        except DjangoValidationError as error:
            return _refused(error)
        names = {c.code: c for c in Currency.objects.filter(code=code)}
        return Response(org_currency_row(row, names, _today()), status=status.HTTP_201_CREATED)

    @requires_permission(CURRENCIES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="currencies_document_options",
        request=DocumentOptionsSerializer,
        responses={200: dict},
    )
    def patch(self, request: Request, org: Any) -> Response:
        """R-02-T09: the document option "always show the currency code" (audited by the
        settings row's diff)."""
        from numo9.orgsettings.service import get_settings

        data = DocumentOptionsSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        settings_row = get_settings(current_org())
        settings_row.documents_show_currency_code = data.validated_data["show_currency_code"]
        settings_row.save()
        return Response(_settings_payload())


class CurrencyDetailView(APIView):
    queryset = OrgCurrency._base_manager.none()

    @requires_permission(CURRENCIES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="currencies_update", request=CurrencyPatchSerializer, responses={200: dict}
    )
    def patch(self, request: Request, org: Any, currency: str) -> Response:
        row = _org_currency(currency)
        data = CurrencyPatchSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        row.is_enabled = data.validated_data["is_enabled"]
        row.save(update_fields=["is_enabled", "updated_at"])
        names = {c.code: c for c in Currency.objects.filter(code=row.currency)}
        return Response(org_currency_row(row, names, _today()))


class BaseCurrencyView(APIView):
    @requires_permission(CURRENCIES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="currencies_base_change",
        request=CurrencyCodeSerializer,
        responses={200: dict},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = CurrencyCodeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        organisation = current_org()
        try:
            change_base_currency(organisation, data.validated_data["code"], user=_user(request))
        except DjangoValidationError as error:
            locked = base_currency_locked(organisation)
            return _refused(error, status.HTTP_409_CONFLICT if locked else 400)
        return Response(_settings_payload())


class OverrideSerializer(serializers.Serializer[Any]):
    currency = serializers.CharField(max_length=3)
    to = serializers.CharField(max_length=3, required=False, allow_blank=True, default="")
    date = serializers.DateField()
    rate = serializers.CharField(max_length=40)
    reason = serializers.CharField(max_length=500, allow_blank=True)


class ReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500, allow_blank=True)


def _user(request: Request) -> Any:
    user = request.user
    return user if getattr(user, "is_authenticated", False) else None


def history(
    source: str, target: str, start: dt.date, end: dt.date, provider: str = BANK_OF_CANADA
) -> list[dict[str, Any]]:
    """Day-by-day feed rate (source → target) and the organisation's override, oldest first."""

    codes = [c for c in (source, target) if c != CAD]
    feed: dict[dt.date, dict[str, Decimal]] = {}
    for row in FeedRate.objects.filter(
        provider=provider, currency__in=codes, date__gte=start, date__lte=end
    ).values("date", "currency", "rate"):
        feed.setdefault(row["date"], {})[row["currency"]] = row["rate"]
    own: dict[dt.date, ExchangeRate] = {}
    for rate in ExchangeRate.objects.filter(
        deleted_at__isnull=True,
        source=RateSource.MANUAL,
        from_currency=source,
        to_currency=target,
        date__gte=start,
        date__lte=end,
    ):
        own[rate.date] = rate
    days = sorted(set(feed) | set(own))
    rows: list[dict[str, Any]] = []
    for day in days:
        published = {**feed.get(day, {}), CAD: Decimal(1)}
        feed_rate = (
            _rate_text(quantize_rate(published[source] / published[target]))
            if source in published and target in published
            else None
        )
        override = own.get(day)
        rows.append(
            {
                "date": day.isoformat(),
                "feed_rate": feed_rate,
                "override": exchange_rate_row(override) if override else None,
                "rate": exchange_rate_row(override)["rate"] if override else feed_rate,
            }
        )
    return rows


class ExchangeRateListView(APIView):
    queryset = ExchangeRate._base_manager.none()

    @requires_permission(CURRENCIES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="exchange_rates_list", responses={200: dict})
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        organisation = current_org()
        source = _code(params.get("currency"))
        target = _code(params.get("to") or base_currency(organisation), "to")
        end = _day(params.get("date_to"), "date_to", _today())
        start = _day(
            params.get("date_from"), "date_from", end - dt.timedelta(days=DEFAULT_HISTORY_DAYS)
        )
        if start > end or (end - start).days > MAX_HISTORY_DAYS:
            raise serializers.ValidationError(
                {"date_from": [_("Choose at most %(days)d days.") % {"days": MAX_HISTORY_DAYS}]}
            )
        return Response(
            {
                "currency": source,
                "to": target,
                "date_from": start.isoformat(),
                "date_to": end.isoformat(),
                "results": history(source, target, start, end),
            }
        )

    @requires_permission(CURRENCIES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="exchange_rates_override", request=OverrideSerializer, responses={201: dict}
    )
    def post(self, request: Request, org: Any) -> Response:
        data = OverrideSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        try:
            row = set_manual_rate(
                current_org(),
                values["currency"],
                values["date"],
                values["rate"],
                values["reason"],
                to_currency=values["to"] or None,
                user=_user(request),
            )
        except DjangoValidationError as error:
            return _refused(error)
        return Response(exchange_rate_row(row), status=status.HTTP_201_CREATED)


class ExchangeRateDetailView(APIView):
    queryset = ExchangeRate._base_manager.none()

    @requires_permission(CURRENCIES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="exchange_rates_remove", request=ReasonSerializer, responses={204: None}
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        row: ExchangeRate | None = ExchangeRate.objects.filter(
            deleted_at__isnull=True, public_id=public_id, source=RateSource.MANUAL
        ).first()
        if row is None:
            raise NotFound(_("That exchange rate doesn't exist."))
        data = ReasonSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            remove_manual_rate(
                current_org(),
                row.from_currency,
                row.date,
                data.validated_data["reason"],
                to_currency=row.to_currency,
                user=_user(request),
            )
        except DjangoValidationError as error:
            return _refused(error)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ExchangeRateResolveView(APIView):
    @requires_permission(CURRENCIES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="exchange_rates_resolve", responses={200: dict})
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        organisation = current_org()
        source = _code(params.get("currency"))
        target = _code(params.get("to") or base_currency(organisation), "to")
        day = _day(params.get("date"), "date", _today())
        try:
            resolved = resolve_rate(organisation, source, day, target)
        except RateMissing as error:
            return Response(
                {
                    "code": "currencies.rate.missing",
                    "detail": str(error.message % error.params),
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(resolved_row(resolved))
