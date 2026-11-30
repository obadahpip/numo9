"""Manual exchange-rate overrides (R-01-T05).

``set_manual_rate(organisation, from_currency, date, rate, reason, to_currency=None, user=None)``
records the organisation's own rate for a day — the rate on the bank statement, the rate the
customer agreed — which then wins over the feed for documents of that date (R-01-T04). A reason
is required (also a database check); setting a new rate for a day that already has an override
updates it. Both the row's field diff (``currencies.exchangerate.created`` / ``.updated``) and a
``currencies.rate.overridden`` event reach the audit log: the latter records the rate the
override replaced (the previous override, else what the resolver would have used) and the reason.

``remove_manual_rate(organisation, from_currency, date, reason, …)`` soft-deletes the override
(audited with the reason); documents of that date go back to the feed.

Errors are ``ValidationError`` with codes ``currencies.rate.reason_required``,
``currencies.rate.not_positive``, ``currencies.rate.same_currency``,
``currencies.rate.currency_not_enabled`` and ``currencies.rate.no_override``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.audit.service import record
from numo9.contacts.validators import ISO_4217
from numo9.tenancy.context import org_context

from .models import RATE_DECIMALS, ExchangeRate, OrgCurrency, RateSource
from .rates import RateMissing, base_currency, resolve_rate

MAX_REASON = 500


def _error(field: str, message: Any, error_code: str, **params: Any) -> ValidationError:
    return ValidationError(
        {field: ValidationError(message, code=error_code, params=params or None)}
    )


def parse_rate(value: Any) -> Decimal:
    """``1.3684`` / ``"1.3684"`` → Decimal (above zero, at most 10 decimals)."""
    try:
        rate = Decimal(str(value).strip())
    except (InvalidOperation, AttributeError):
        rate = Decimal(0)
    if not rate.is_finite() or rate <= 0:
        raise _error(
            "rate", _("Enter a rate above zero, e.g. 1.3684."), "currencies.rate.not_positive"
        )
    exponent = rate.as_tuple().exponent
    if isinstance(exponent, int) and -exponent > RATE_DECIMALS:
        rate = rate.quantize(Decimal(1).scaleb(-RATE_DECIMALS))
    return rate


def enabled_currencies(organisation: Any) -> set[str]:
    """The organisation's base currency and the currencies it enabled."""
    with org_context(organisation):
        codes = set(
            OrgCurrency.objects.filter(deleted_at__isnull=True, is_enabled=True).values_list(
                "currency", flat=True
            )
        )
    return codes | {base_currency(organisation)}


def _check_pair(organisation: Any, source: str, target: str) -> None:
    if source == target:
        raise _error(
            "to_currency",
            _("A rate converts between two different currencies."),
            "currencies.rate.same_currency",
        )
    enabled = enabled_currencies(organisation)
    for field, code in (("from_currency", source), ("to_currency", target)):
        if code not in ISO_4217 or code not in enabled:
            raise _error(
                field,
                _("Turn on %(code)s under Currencies before entering its rate."),
                "currencies.rate.currency_not_enabled",
                code=code,
            )


def _reason(reason: str) -> str:
    cleaned = (reason or "").strip()
    if not cleaned:
        raise _error(
            "reason",
            _("Say why this rate replaces the published one, e.g. “Rate on the bank statement”."),
            "currencies.rate.reason_required",
        )
    return cleaned[:MAX_REASON]


def set_manual_rate(
    organisation: Any,
    from_currency: str,
    date: dt.date,
    rate: Any,
    reason: str,
    *,
    to_currency: str | None = None,
    user: Any = None,
) -> ExchangeRate:
    """Record (or replace) the manual rate of the day (module docstring)."""
    source = from_currency.strip().upper()
    target = (to_currency or base_currency(organisation)).strip().upper()
    value = parse_rate(rate)
    why = _reason(reason)
    _check_pair(organisation, source, target)
    with org_context(organisation), transaction.atomic():
        existing: ExchangeRate | None = (
            ExchangeRate.objects.select_for_update()
            .filter(
                deleted_at__isnull=True,
                date=date,
                from_currency=source,
                to_currency=target,
                source=RateSource.MANUAL,
            )
            .first()
        )
        if existing is not None:
            replaced: Decimal | None = existing.rate
            replaced_source = RateSource.MANUAL.value
            existing.rate, existing.reason = value, why
            existing.save()
            row: ExchangeRate = existing
        else:
            try:
                before = resolve_rate(organisation, source, date, target)
                replaced, replaced_source = before.rate, before.source
            except RateMissing:
                replaced, replaced_source = None, ""
            row = ExchangeRate(
                organisation=organisation,
                date=date,
                from_currency=source,
                to_currency=target,
                rate=value,
                source=RateSource.MANUAL,
                reason=why,
                created_by=user if getattr(user, "pk", None) else None,
            )
            row.save()
        record(
            "currencies.rate.overridden",
            obj=row,
            changes={"rate": [str(replaced) if replaced is not None else None, str(value)]},
            meta={
                "date": date.isoformat(),
                "pair": f"{source}/{target}",
                "reason": why,
                "replaced_source": replaced_source,
            },
            actor=user,
        )
    return row


def remove_manual_rate(
    organisation: Any,
    from_currency: str,
    date: dt.date,
    reason: str,
    *,
    to_currency: str | None = None,
    user: Any = None,
) -> None:
    """Withdraw the manual rate of the day; documents go back to the feed."""
    source = from_currency.strip().upper()
    target = (to_currency or base_currency(organisation)).strip().upper()
    why = _reason(reason)
    with org_context(organisation), transaction.atomic():
        row = (
            ExchangeRate.objects.select_for_update()
            .filter(
                deleted_at__isnull=True,
                date=date,
                from_currency=source,
                to_currency=target,
                source=RateSource.MANUAL,
            )
            .first()
        )
        if row is None:
            raise _error(
                "date",
                _("There's no manual %(from)s rate on %(date)s to remove."),
                "currencies.rate.no_override",
                **{"from": source, "date": date.isoformat()},
            )
        rate = row.rate
        row.soft_delete()
        record(
            "currencies.rate.override_removed",
            obj=row,
            changes={"rate": [str(rate), None]},
            meta={"date": date.isoformat(), "pair": f"{source}/{target}", "reason": why},
            actor=user,
        )
