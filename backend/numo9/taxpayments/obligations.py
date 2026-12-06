"""Obligation builders (G-09-T04 … T06) — ``TaxObligation`` rows from their sources.

Each builder reads its source and **upserts** one obligation per natural key, in the
organisation's context; it sets what the source knows — label, registration, program account,
period, due date, ``amount_due``, ``paid_elsewhere``, ``return_filed``, details — and **never**
``amount_paid`` (confirmed tax payments only, G-09-T17). ``refresh(organisation)`` runs them all
(``BUILDERS``) and returns the obligations touched.

- **GST/HST and QST** (T04, ``build_sales_tax``) — every filing period of the organisation's RT
  and QST registrations that has a return (the current version — the filed one, or the draft in
  progress): the amount due is the return's line **113 C** (GST34) / **213** (FPZ-500); negative =
  refund expected (never payable); ``return_filed`` tells the pre-flight; due date = the period's
  payment due date (G-03a). An obligation appears once the period's return is prepared (the
  return computes the lines); a stopped registration keeps its last period.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import ZERO, Agency, ObligationKind, TaxObligation

#: The return line that holds the balance owing (positive) or the refund (negative).
BALANCE_LINES = {"rt": "113C", "qst": "213"}
KIND_OF = {"rt": ObligationKind.GST_HST, "qst": ObligationKind.QST}
AGENCY_OF = {"rt": Agency.CRA, "qst": Agency.RQ}


def money(value: Any) -> Decimal:
    try:
        return Decimal(str(value if value not in (None, "") else "0")).quantize(Decimal("0.01"))
    except ArithmeticError:
        return ZERO


def upsert(organisation: Any, natural_key: str, **values: Any) -> TaxObligation:
    """Create or update the obligation of ``natural_key`` — never its ``amount_paid``."""
    values.pop("amount_paid", None)
    with transaction.atomic():
        row = (
            TaxObligation.objects.select_for_update()
            .filter(natural_key=natural_key, deleted_at__isnull=True)
            .first()
        )
        if row is None:
            row = TaxObligation(organisation=organisation, natural_key=natural_key)
        for field, value in values.items():
            setattr(row, field, value)
        row.refreshed_at = timezone.now()
        row.save()
    return row


def _period_label(kind: str, start: dt.date, end: dt.date) -> str:
    name = _("GST/HST") if kind == ObligationKind.GST_HST else _("QST")
    return _("%(tax)s — %(start)s to %(end)s") % {
        "tax": name,
        "start": start.isoformat(),
        "end": end.isoformat(),
    }


def build_sales_tax(organisation: Any) -> list[TaxObligation]:
    """GST/HST and QST obligations (module docstring)."""
    from numo9.tax.models import FilingPeriod, ReturnStatus, TaxReturn

    touched: list[TaxObligation] = []
    with org_context(organisation):
        periods = (
            FilingPeriod.objects.filter(registration__type__in=list(BALANCE_LINES))
            .select_related("registration")
            .order_by("start")
        )
        for period in periods:
            current = (
                TaxReturn.objects.filter(period=period, deleted_at__isnull=True)
                .order_by("-version")
                .first()
            )
            if current is None:
                continue
            registration = period.registration
            line = BALANCE_LINES[registration.type]
            kind = KIND_OF[registration.type]
            touched.append(
                upsert(
                    organisation,
                    f"{kind}:{period.public_id}",
                    kind=kind,
                    agency=AGENCY_OF[registration.type],
                    registration=registration,
                    program_account=registration.number,
                    label=_period_label(kind, period.start, period.end),
                    period_start=period.start,
                    period_end=period.end,
                    due_date=period.payment_due_date,
                    amount_due=money(current.lines.get(line)),
                    paid_elsewhere=ZERO,
                    return_filed=current.status in (ReturnStatus.FILED, ReturnStatus.AMENDED),
                    source_type="tax.filingperiod",
                    source_ref=str(period.public_id),
                    details={
                        "return": str(current.public_id),
                        "return_version": current.version,
                        "return_status": current.status,
                        "line": line,
                    },
                )
            )
    return touched


Builder = Callable[[Any], list[TaxObligation]]

#: Every builder, in order (T05 payroll and T06 corporate / provincial register themselves).
BUILDERS: dict[str, Builder] = {"sales_tax": build_sales_tax}


def refresh(organisation: Any, kinds: Iterable[str] | None = None) -> list[TaxObligation]:
    """Run the builders (all, or the named ones) for the organisation; the obligations touched."""
    wanted = set(kinds) if kinds is not None else None
    touched: list[TaxObligation] = []
    for name, builder in BUILDERS.items():
        if wanted is None or name in wanted:
            touched.extend(builder(organisation))
    return touched
