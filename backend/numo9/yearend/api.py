"""Year-end endpoints, under ``/api/v1/o/<org>/payroll/year-end/``.

- ``GET transmitter`` / ``PUT transmitter`` (N-08-T04) — the T619 transmitter settings shown in
  payroll settings: values (prefilled from the organisation settings until saved), whether the
  T619 has everything it needs (``complete`` + ``missing`` field names), the number format
  recognised and the choices. A refusal is 400 ``{"code": "yearend.transmitter.invalid",
  "errors": {field: [message]}}``. Permissions ``payroll.yearend.view`` / ``.manage``.
- T5 worksheet (N-08-T11): ``GET / POST t5/accounts`` + ``DELETE t5/accounts/<id>`` (flagged
  ledger accounts), ``GET / POST t5/recipients`` + ``GET / PATCH / DELETE t5/recipients/<id>``
  (SIN / BN write-only, answers carry the masked identifier only; 409
  ``yearend.t5_recipient.in_use``), ``GET <year>/t5/worksheet``, ``POST
  <year>/t5/worksheet/refresh`` (ledger lines → payments), ``POST <year>/t5/payments`` (manual)
  and ``PATCH / DELETE <year>/t5/payments/<id>`` (recipient; manual ones also kind, amount, date;
  a ledger payment can't be deleted or re-valued here: 409 / 400).

- The hub (N-08-T20), under ``<year>/``: ``GET <year>`` overview (status, due date, readiness
  cards, per type slips / totals / latest filing, schema installed) and ``PATCH <year>`` (T5 RZ
  account; creates the slip year); ``POST <year>/build`` (rebuild T4A / T5 — and T4 once its
  builder is registered — of an open year); ``GET <year>/slips?type=`` grid, ``GET / PATCH
  <year>/slips/<id>`` (detail + history; change → in place while open, amended slip after
  generation), ``POST <year>/slips/<id>/cancel``, ``GET <year>/slips/<id>/pdf?language=`` and
  ``GET <year>/slips.pdf?type=`` (employee copies); ``POST <year>/review | reopen | generate``;
  ``GET <year>/filings``, ``GET <year>/filings/<id>``, ``GET <year>/filings/<id>/xml``, ``POST
  <year>/filings/<id>/validate`` (409 ``yearend.schema.missing`` without the CRA bundle);
  ``POST <year>/amendments`` (amended return of a type); ``GET <year>/rl1`` (JSON, SIN masked
  unless ``payroll.sin.view``) and ``GET <year>/rl1.csv`` (needs ``payroll.sin.view``).

Feature keys ``payroll.yearend.read`` / ``payroll.yearend.write`` (catalogue 0023, N-08-T20).
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.orgsettings.locks import acting_user
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .models import (
    MAX_TAX_YEAR,
    MIN_TAX_YEAR,
    Slip,
    SlipFiling,
    SlipYear,
    T5AccountFlag,
    T5IncomeKind,
    T5Payment,
    T5PaymentSource,
    T5Recipient,
    TransmitterLanguage,
    TransmitterSettings,
    TransmitterType,
)
from .permissions import YEAREND_MANAGE, YEAREND_VIEW
from .t5 import accounts_json, recipient_json, refresh_worksheet, worksheet
from .transmitter import FIELDS, save_transmitter, transmitter_for

#: Reveal full SINs (numo9.people.permissions.SIN_VIEW): the XML file and the RL-1 CSV.
SIN_VIEW_KEY = "payroll.sin.view"

READ = "payroll.yearend.read"
WRITE = "payroll.yearend.write"


def refusal(error: DjangoValidationError, code: str) -> Response:
    errors = {
        field: [str(m) for m in messages]
        for field, messages in getattr(error, "message_dict", {"__all__": error.messages}).items()
    }
    return Response({"code": code, "errors": errors}, status=status.HTTP_400_BAD_REQUEST)


def _choices(choices: Any) -> list[dict[str, str]]:
    return [{"value": value, "label": str(label)} for value, label in choices]


def transmitter_json(row: TransmitterSettings) -> dict[str, Any]:
    return {
        **{name: getattr(row, name) for name in FIELDS},
        "saved": row.pk is not None,
        "number_kind": row.number_kind,
        "complete": row.complete,
        "missing": row.missing(),
        "choices": {
            "transmitter_type": _choices(TransmitterType.choices),
            "language": _choices(TransmitterLanguage.choices),
        },
    }


class TransmitterView(APIView):
    queryset = TransmitterSettings._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_transmitter",
        summary="The T619 transmitter settings (number, type, contact)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(transmitter_json(transmitter_for(current_org())))

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_transmitter_update",
        summary="Save the T619 transmitter settings",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        data = request.data if isinstance(request.data, dict) else {}
        try:
            row = save_transmitter(current_org(), data, acting_user())
        except DjangoValidationError as error:
            return refusal(error, "yearend.transmitter.invalid")
        return Response(transmitter_json(row))


# ---- T5 worksheet (N-08-T11) ------------------------------------------------------------------

RECIPIENT_FIELDS: tuple[str, ...] = (
    "recipient_type",
    "last_name",
    "first_name",
    "second_holder",
    "business_name",
    "address_line1",
    "address_line2",
    "city",
    "province",
    "postal_code",
    "country",
)


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


def _get(model: Any, public_id: Any) -> Any:
    found = model.objects.filter(public_id=_uuid(public_id), deleted_at__isnull=True).first()
    if found is None:
        raise NotFound(_("There's nothing with this id in this organisation."))
    return found


def _body(request: Request) -> dict[str, Any]:
    return request.data if isinstance(request.data, dict) else {}


def _year(value: Any) -> int:
    year = int(value)
    if not MIN_TAX_YEAR <= year <= MAX_TAX_YEAR:
        raise NotFound(_("There's no such tax year."))
    return year


def recipient_detail(recipient: T5Recipient) -> dict[str, Any]:
    return {
        **(recipient_json(recipient) or {}),
        **{name: getattr(recipient, name) for name in RECIPIENT_FIELDS},
        "contact": (
            {"id": str(recipient.contact.public_id), "name": recipient.contact.display_name}
            if recipient.contact is not None
            else None
        ),
    }


def _apply_recipient(recipient: T5Recipient, data: dict[str, Any]) -> None:
    for name in RECIPIENT_FIELDS:
        if name in data:
            setattr(recipient, name, "" if data[name] is None else str(data[name]))
    # SIN / BN are write-only: sent to set or replace, never returned
    for name in ("sin", "bn"):
        if name in data:
            setattr(recipient, name, "" if data[name] is None else str(data[name]))
    if "contact" in data:
        from numo9.contacts.models import Contact

        if data["contact"] in (None, ""):
            recipient.contact = None
        else:
            contact = Contact.objects.filter(public_id=_uuid(data["contact"])).first()
            if contact is None:
                raise DjangoValidationError(
                    {"contact": [_("There's no contact with this id in this organisation.")]}
                )
            recipient.contact = contact


class T5AccountsView(APIView):
    queryset = T5AccountFlag._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="payroll_yearend_t5_accounts", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        return Response({"results": accounts_json()})

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_account_flag",
        summary="Flag a ledger account as T5 dividends or interest paid",
        request=OpenApiTypes.OBJECT,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.ledger.models import Account

        data = _body(request)
        given = _uuid(data.get("account"))
        account = None if given is None else Account.objects.filter(public_id=given).first()
        kind = str(data.get("kind", ""))
        errors: dict[str, list[str]] = {}
        if account is None:
            errors["account"] = [_("There's no account with this id in this organisation.")]
        if kind not in T5IncomeKind.values:
            errors["kind"] = [_("Choose dividends or interest.")]
        if (
            not errors
            and T5AccountFlag.objects.filter(account=account, deleted_at__isnull=True).exists()
        ):
            errors["account"] = [_("This account is already on the T5 worksheet.")]
        if errors:
            return Response(
                {"code": "yearend.t5_account.invalid", "errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        flag = T5AccountFlag(organisation=current_org(), account=account, kind=kind)
        flag.save()
        return Response({"id": str(flag.public_id), "kind": kind}, status=status.HTTP_201_CREATED)


class T5AccountView(APIView):
    queryset = T5AccountFlag._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="payroll_yearend_t5_account_unflag", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        _get(T5AccountFlag, public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class T5RecipientsView(APIView):
    queryset = T5Recipient._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_t5_recipients", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = T5Recipient.objects.filter(deleted_at__isnull=True).select_related("contact")
        return Response({"results": [recipient_detail(r) for r in rows]})

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_recipient_create",
        summary="Add a T5 recipient (SIN / BN write-only, stored encrypted)",
        request=OpenApiTypes.OBJECT,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        recipient = T5Recipient(organisation=current_org(), created_by=acting_user())
        try:
            _apply_recipient(recipient, _body(request))
            recipient.save()
        except DjangoValidationError as error:
            return refusal(error, "yearend.t5_recipient.invalid")
        return Response(recipient_detail(recipient), status=status.HTTP_201_CREATED)


class T5RecipientView(APIView):
    queryset = T5Recipient._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_t5_recipient", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(recipient_detail(_get(T5Recipient, public_id)))

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_recipient_update",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        recipient = _get(T5Recipient, public_id)
        try:
            _apply_recipient(recipient, _body(request))
            recipient.save()
        except DjangoValidationError as error:
            return refusal(error, "yearend.t5_recipient.invalid")
        return Response(recipient_detail(recipient))

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_recipient_delete",
        responses={204: None, 409: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        recipient = _get(T5Recipient, public_id)
        if T5Payment.objects.filter(recipient=recipient, deleted_at__isnull=True).exists():
            return Response(
                {
                    "code": "yearend.t5_recipient.in_use",
                    "detail": _("Payments on the worksheet name this recipient: move them first."),
                },
                status=status.HTTP_409_CONFLICT,
            )
        recipient.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class T5WorksheetView(APIView):
    queryset = T5Payment._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_t5_worksheet",
        summary="The T5 worksheet of a tax year: payments, totals, recipients, problems",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, year: int) -> Response:
        return Response(worksheet(current_org(), _year(year)))


class T5RefreshView(APIView):
    queryset = T5Payment._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_refresh",
        summary="List the year's journal lines on the flagged accounts on the worksheet",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, year: int) -> Response:
        organisation = current_org()
        result = refresh_worksheet(organisation, _year(year))
        return Response(
            {
                **worksheet(organisation, int(year)),
                "refreshed": {
                    "added": result.added,
                    "removed": result.removed,
                    "matched": result.matched,
                },
            }
        )


def _apply_payment(payment: T5Payment, data: dict[str, Any]) -> None:
    manual = payment.source == T5PaymentSource.MANUAL
    if "recipient" in data:
        payment.recipient = (
            None if data["recipient"] in (None, "") else _get(T5Recipient, data["recipient"])
        )
    if manual:
        if "kind" in data:
            payment.kind = str(data["kind"])
        if "description" in data:
            payment.description = str(data["description"] or "")[:200]
        try:
            if "amount" in data:
                payment.amount = Decimal(str(data["amount"]))
            if "date" in data:
                payment.date = dt.date.fromisoformat(str(data["date"]))
        except (InvalidOperation, ValueError) as error:
            raise DjangoValidationError(
                {"amount" if "amount" in data else "date": [_("Enter a valid value.")]}
            ) from error
    elif {"kind", "amount", "date"} & set(data):
        raise DjangoValidationError(
            {"amount": [_("A payment from the ledger changes in its journal, not here.")]}
        )


class T5PaymentsView(APIView):
    queryset = T5Payment._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_payment_create",
        summary="Enter a dividend or interest payment on the T5 worksheet",
        request=OpenApiTypes.OBJECT,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, year: int) -> Response:
        payment = T5Payment(
            organisation=current_org(),
            tax_year=_year(year),
            source=T5PaymentSource.MANUAL,
            created_by=acting_user(),
        )
        try:
            _apply_payment(payment, _body(request))
            payment.save()
        except DjangoValidationError as error:
            return refusal(error, "yearend.t5_payment.invalid")
        return Response({"id": str(payment.public_id)}, status=status.HTTP_201_CREATED)


class T5PaymentView(APIView):
    queryset = T5Payment._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_payment_update",
        summary="Choose a payment's recipient (manual payments: also kind, amount, date)",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, year: int, public_id: Any) -> Response:
        payment = _get(T5Payment, public_id)
        if payment.tax_year != _year(year):
            raise NotFound(_("There's nothing with this id in this organisation."))
        try:
            _apply_payment(payment, _body(request))
            payment.save()
        except DjangoValidationError as error:
            return refusal(error, "yearend.t5_payment.invalid")
        return Response({"id": str(payment.public_id)})

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_payment_delete",
        responses={204: None, 409: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, year: int, public_id: Any) -> Response:
        payment = _get(T5Payment, public_id)
        if payment.tax_year != _year(year):
            raise NotFound(_("There's nothing with this id in this organisation."))
        if payment.source != T5PaymentSource.MANUAL:
            return Response(
                {
                    "code": "yearend.t5_payment.ledger",
                    "detail": _(
                        "A payment from the ledger goes away when its journal is reversed."
                    ),
                },
                status=status.HTTP_409_CONFLICT,
            )
        payment.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---- the year-end hub (N-08-T20) ---------------------------------------------------------------


def _slip_year(year: Any, *, create: bool = False) -> Any:
    from .hub import slip_year_for

    found = slip_year_for(current_org(), _year(year), create=create)
    if found is None:
        raise NotFound(_("There are no slips for this tax year yet."))
    return found


def _slip_of(slip_year: Any, public_id: Any) -> Any:
    from .models import Slip

    found = (
        Slip.objects.filter(
            slip_year=slip_year, public_id=_uuid(public_id), deleted_at__isnull=True
        )
        .select_related("worker", "contact", "recipient", "replaces")
        .first()
    )
    if found is None:
        raise NotFound(_("There's nothing with this id in this organisation."))
    return found


def _filing_of(slip_year: Any, public_id: Any) -> Any:
    from .models import SlipFiling

    found = SlipFiling.objects.filter(
        slip_year=slip_year, public_id=_uuid(public_id), deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound(_("There's nothing with this id in this organisation."))
    return found


def _slip_type(value: Any) -> str:
    from .models import SlipType

    text = str(value or "").lower()
    if text not in SlipType.values:
        raise DjangoValidationError({"type": [_("Choose T4, T4A or T5.")]})
    return text


def _can(request: Request, key: str) -> bool:
    from numo9.rbac.resolver import has_perm

    organisation = current_org()
    return organisation is not None and bool(has_perm(request.user, organisation, key))


def _also_needs(request: Request, key: str) -> None:
    """A second permission the handler checks itself (the declared one is payroll.sin.view)."""
    from rest_framework.exceptions import PermissionDenied

    if not _can(request, key):
        raise PermissionDenied(_("You don't have permission to do this."))


class YearOverviewView(APIView):
    queryset = SlipYear._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_overview",
        summary="The year-end hub of a tax year: status, due date, readiness, slips, filings",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, year: int) -> Response:
        from .hub import overview

        return Response(overview(current_org(), _year(year)))

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_update",
        summary="Start the year-end of a tax year / set the T5 filer account (RZ)",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, year: int) -> Response:
        import re

        from .hub import overview

        slip_year = _slip_year(year, create=True)
        data = _body(request)
        if "rz_account" in data:
            value = re.sub(r"[\s-]", "", str(data["rz_account"] or "")).upper()
            if value and not re.fullmatch(r"\d{9}RZ\d{4}", value):
                return Response(
                    {
                        "code": "yearend.slip_year.invalid",
                        "errors": {
                            "rz_account": [
                                _("Enter the 15-character RZ account, e.g. 123456789RZ0001.")
                            ]
                        },
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            slip_year.rz_account = value
            slip_year.save()
        return Response(overview(current_org(), slip_year.tax_year))


class YearBuildView(APIView):
    queryset = Slip._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_build",
        summary="Rebuild the slips of an open year (T4A, T5; T4 once its builder is installed)",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, year: int) -> Response:
        from .hub import BUILDERS

        slip_year = _slip_year(year, create=True)
        wanted = _body(request).get("types") or list(BUILDERS)
        results: dict[str, Any] = {}
        try:
            for slip_type in wanted:
                key = _slip_type(slip_type)
                builder = BUILDERS.get(key)
                if builder is None:
                    results[key] = {"available": False}
                    continue
                built = builder(slip_year, acting_user())
                results[key] = {
                    "available": True,
                    "created": built.created,
                    "updated": built.updated,
                    "removed": built.removed,
                }
        except DjangoValidationError as error:
            return refusal(error, "yearend.build.refused")
        return Response({"results": results})


class YearSlipsView(APIView):
    queryset = Slip._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_slips",
        summary="The current slips of a type (review grid) with the Summary totals",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, year: int) -> Response:
        from .hub import current_slips, slip_json, slip_year_for
        from .summaries import compute_summary

        try:
            slip_type = _slip_type(request.query_params.get("type", "t4"))
        except DjangoValidationError as error:
            return refusal(error, "yearend.slips.invalid")
        slip_year = slip_year_for(current_org(), _year(year))
        if slip_year is None:  # nothing built for the year yet: an empty grid, not a 404
            empty = {
                "slip_count": 0,
                "totals": {},
                "lines": {},
                "remittances": None,
                "difference": None,
            }
            return Response({"slip_type": slip_type, "results": [], "summary": empty})
        summary = compute_summary(slip_year, slip_type)
        return Response(
            {
                "slip_type": slip_type,
                "results": [slip_json(s) for s in current_slips(slip_year, slip_type)],
                "summary": {
                    "slip_count": summary.slip_count,
                    "totals": {k: f"{v:.2f}" for k, v in summary.totals.items()},
                    "lines": {k: str(v) for k, v in summary.lines.items()},
                    "remittances": (
                        None if summary.remittances is None else f"{summary.remittances:.2f}"
                    ),
                    "difference": (
                        None if summary.difference is None else f"{summary.difference:.2f}"
                    ),
                },
            }
        )


class YearSlipView(APIView):
    queryset = Slip._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_slip",
        summary="One slip with its history (original, amended, cancelled; the filings)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, year: int, public_id: Any) -> Response:
        from .amendments import history
        from .hub import filing_json, slip_json

        slip = _slip_of(_slip_year(year), public_id)
        return Response(
            {
                **slip_json(slip),
                "history": [
                    {**slip_json(e.slip), "filings": [filing_json(f) for f in e.filings]}
                    for e in history(slip)
                ],
            }
        )

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_slip_change",
        summary="Correct a slip (in place while open; an amended slip after generation)",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, year: int, public_id: Any) -> Response:
        from .amendments import change_slip
        from .hub import slip_json

        slip = _slip_of(_slip_year(year), public_id)
        data = _body(request)
        boxes = data.get("boxes")
        details = data.get("details")
        try:
            if boxes is not None and not isinstance(boxes, dict):
                raise DjangoValidationError({"boxes": [_("Box amounts must be a mapping.")]})
            if details is not None and not isinstance(details, dict):
                raise DjangoValidationError({"details": [_("Slip fields must be a mapping.")]})
            changed = change_slip(
                slip,
                boxes=boxes,
                details=details,
                reason=str(data.get("reason") or ""),
                user=acting_user(),
            )
        except DjangoValidationError as error:
            return refusal(error, "yearend.slip.invalid")
        return Response(slip_json(changed))


class YearSlipCancelView(APIView):
    queryset = Slip._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_slip_cancel",
        summary="Cancel a filed slip (a cancelled slip replaces it) or remove an unfiled one",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 204: None, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, year: int, public_id: Any) -> Response:
        from .amendments import cancel_slip
        from .hub import slip_json

        slip = _slip_of(_slip_year(year), public_id)
        try:
            cancelled = cancel_slip(
                slip, reason=str(_body(request).get("reason") or ""), user=acting_user()
            )
        except DjangoValidationError as error:
            return refusal(error, "yearend.slip.invalid")
        if cancelled is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(slip_json(cancelled))


def _pdf_response(content: bytes, name: str) -> Any:
    from django.http import HttpResponse

    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


class YearSlipPdfView(APIView):
    queryset = Slip._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_slip_pdf",
        summary="The employee / recipient copy of a slip (PDF, English or French)",
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, year: int, public_id: Any) -> Any:
        from .pdf import render_slip_pdf

        slip = _slip_of(_slip_year(year), public_id)
        language = request.query_params.get("language") or None
        if language not in (None, "en-ca", "fr-ca"):
            language = None
        rendered = render_slip_pdf(slip, language)
        return _pdf_response(rendered.pdf, rendered.file_name)


class YearSlipsPdfView(APIView):
    queryset = Slip._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_slips_pdf",
        summary="Every current slip of a type in one PDF (one copy per page)",
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, year: int) -> Any:
        from .hub import current_slips
        from .models import ReportType
        from .pdf import render_slips_pdf

        slip_year = _slip_year(year)
        try:
            slip_type = _slip_type(request.query_params.get("type", "t4"))
        except DjangoValidationError as error:
            return refusal(error, "yearend.slips.invalid")
        slips = [
            s for s in current_slips(slip_year, slip_type) if s.report_type != ReportType.CANCELLED
        ]
        if not slips:
            raise NotFound(_("There are no slips of this type to print."))
        language = request.query_params.get("language") or "en-ca"
        language = language if language in ("en-ca", "fr-ca") else "en-ca"
        content = render_slips_pdf(slips, language)
        return _pdf_response(content, f"{slip_type.upper()}-{slip_year.tax_year}-copies.pdf")


class YearTransitionView(APIView):
    queryset = SlipYear._base_manager.none()
    action = ""

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_transition",
        summary="Review, reopen or generate the year (generate writes the XML returns)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, year: int) -> Response:
        from . import workflow
        from .hub import filing_json, overview

        slip_year = _slip_year(year, create=self.action == "review")
        filings: list[Any] = []
        try:
            if self.action == "review":
                workflow.review(slip_year, acting_user())
            elif self.action == "reopen":
                workflow.reopen(slip_year, acting_user())
            else:
                filings = workflow.generate(slip_year, acting_user())
        except DjangoValidationError as error:
            return refusal(error, f"yearend.{self.action}.refused")
        return Response(
            {
                **overview(current_org(), slip_year.tax_year),
                "filings": [filing_json(f) for f in filings],
            }
        )


class YearIssueView(APIView):
    """Issue the year's slips to employees (N-08-T18): self-service + email."""

    queryset = SlipYear._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_issue",
        summary="Issue the generated slips to employees (self-service + email)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, year: int) -> Response:
        from .hub import overview
        from .issue import issue

        slip_year = _slip_year(year)
        try:
            result = issue(slip_year, acting_user())
        except DjangoValidationError as error:
            return refusal(error, "yearend.issue.refused")
        return Response({**overview(current_org(), slip_year.tax_year), "result": result.as_json()})


class YearFilingsView(APIView):
    queryset = SlipFiling._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_filings",
        summary="The XML filings of the year, newest first, with their validation",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, year: int) -> Response:
        from .hub import filing_json, slip_year_for
        from .models import SlipFiling

        slip_year = slip_year_for(current_org(), _year(year))
        if slip_year is None:  # nothing built for the year yet: no filings, not a 404
            return Response({"results": []})
        rows = SlipFiling.objects.filter(slip_year=slip_year, deleted_at__isnull=True).order_by(
            "-created_at"
        )
        return Response({"results": [filing_json(f) for f in rows]})


class YearFilingView(APIView):
    queryset = SlipFiling._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="payroll_yearend_filing", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, year: int, public_id: Any) -> Response:
        from .hub import filing_json

        return Response(filing_json(_filing_of(_slip_year(year), public_id)))


class YearFilingXmlView(APIView):
    queryset = SlipFiling._base_manager.none()

    @requires_permission(SIN_VIEW_KEY)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_filing_xml",
        summary="Download the XML file of a filing (full SINs: payroll.sin.view)",
        responses={(200, "application/xml"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, year: int, public_id: Any) -> Any:
        from django.http import HttpResponse

        _also_needs(request, YEAREND_VIEW.key)
        filing = _filing_of(_slip_year(year), public_id)
        response = HttpResponse(filing.xml.encode("utf-8"), content_type="application/xml")
        response["Content-Disposition"] = f'attachment; filename="{filing.file_name}"'
        return response


class YearFilingValidateView(APIView):
    queryset = SlipFiling._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_filing_validate",
        summary="Validate a filing against the CRA schema of the year",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, year: int, public_id: Any) -> Response:
        from . import xsd
        from .hub import filing_json
        from .validation import validate_filing

        filing = _filing_of(_slip_year(year), public_id)
        try:
            validate_filing(filing)
        except xsd.SchemaBundleMissing as error:
            return Response(
                {"code": "yearend.schema.missing", "detail": str(error)},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(filing_json(filing))


class YearAmendmentsView(APIView):
    queryset = SlipFiling._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_amendments",
        summary="Write the amended return of a slip type (amended and cancelled slips)",
        request=OpenApiTypes.OBJECT,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, year: int) -> Response:
        from .amendments import file_amendments
        from .hub import filing_json

        slip_year = _slip_year(year)
        data = _body(request)
        try:
            slip_type = _slip_type(data.get("type"))
            filing = file_amendments(
                slip_year, slip_type, user=acting_user(), note=str(data.get("note") or "")[:1309]
            )
        except DjangoValidationError as error:
            return refusal(error, "yearend.amendments.refused")
        return Response(filing_json(filing), status=status.HTTP_201_CREATED)


class YearT4ReviewView(APIView):
    queryset = SlipYear._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_t4_review",
        summary="T4 review: PIER-style expected vs deducted CPP / EI and the slips' cap checks",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, year: int) -> Response:
        from .hub import slip_year_for
        from .pier import review
        from .t4_checks import check_year

        tax_year = _year(year)
        slip_year = slip_year_for(current_org(), tax_year)
        data = review(current_org(), tax_year).as_dict()
        data["checks"] = (
            [v.as_dict() for v in check_year(slip_year)] if slip_year is not None else []
        )
        return Response(data)


class YearRL1View(APIView):
    queryset = SlipYear._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_rl1",
        summary="The RL-1 data of the year (Québec employees and their boxes)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, year: int) -> Response:
        from .rl1 import box_title, rl1_export

        data = rl1_export(current_org(), _year(year)).as_json()
        if not _can(request, SIN_VIEW_KEY):
            for row in data["rows"]:
                row["sin"] = f"*** *** {row['sin'][-3:]}" if row["sin"] else ""
        language = getattr(request, "LANGUAGE_CODE", "en") or "en"
        data["box_titles"] = {
            box: box_title(box, language) for row in data["rows"] for box in row["boxes"]
        }
        return Response(data)


class YearRL1CsvView(APIView):
    queryset = SlipYear._base_manager.none()

    @requires_permission(SIN_VIEW_KEY)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_rl1_csv",
        summary="Download the RL-1 data (CSV in the RQ layout; full SINs: payroll.sin.view)",
        responses={(200, "text/csv"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, year: int) -> Any:
        from django.http import HttpResponse

        from .rl1 import rl1_export

        _also_needs(request, YEAREND_VIEW.key)
        tax_year = _year(year)
        content = rl1_export(current_org(), tax_year).csv()
        response = HttpResponse(content.encode("utf-8"), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="RL1-{tax_year}.csv"'
        return response
