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
- **Payroll source deductions** (T05, ``build_payroll``) — every N-07 ``Remittance`` (CRA rows:
  CPP + CPP2 + EI, employee and employer, + income tax; Revenu Québec rows: QPP, QPIP, Québec
  tax, HSF) with something to remit: amount due = the remittance amount, due date = its
  (business-day rolled) due date — per remitter type, so an accelerated remitter has several a
  month —, the components in ``details`` (PD7A order) with the remitter type, gross payroll,
  employees and runs; ``paid_elsewhere`` = what the remittance shows paid beyond this
  obligation's tax payments (N-07's manual record).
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


def _paid_beyond(organisation: Any, natural_key: str, source_paid: Decimal) -> Decimal:
    """What the source shows paid beyond this obligation's own (confirmed) tax payments."""
    current = (
        TaxObligation.objects.filter(natural_key=natural_key, deleted_at__isnull=True)
        .values_list("amount_paid", flat=True)
        .first()
    )
    return max(money(source_paid) - money(current or ZERO), ZERO)


def build_payroll(organisation: Any) -> list[TaxObligation]:
    """Payroll source-deduction obligations from the N-07 remittances (module docstring)."""
    from numo9.remittances.models import AGENCY_FIELDS, Remittance

    touched: list[TaxObligation] = []
    with org_context(organisation):
        rows = (
            Remittance.objects.filter(deleted_at__isnull=True)
            .select_related("registration")
            .order_by("due_date", "agency")
        )
        for remittance in rows:
            amount = money(remittance.amount)
            if amount <= ZERO and money(remittance.paid_amount) <= ZERO:
                continue
            key = f"{ObligationKind.PAYROLL_REMITTANCE}:{remittance.public_id}"
            rq = remittance.agency == Agency.RQ
            label = (
                _("Québec source deductions — %(start)s to %(end)s")
                if rq
                else _("Payroll source deductions — %(start)s to %(end)s")
            ) % {
                "start": remittance.period_start.isoformat(),
                "end": remittance.period_end.isoformat(),
            }
            touched.append(
                upsert(
                    organisation,
                    key,
                    kind=ObligationKind.PAYROLL_REMITTANCE,
                    agency=Agency.RQ if rq else Agency.CRA,
                    registration=remittance.registration,
                    program_account=remittance.registration.number,
                    label=label,
                    period_start=remittance.period_start,
                    period_end=remittance.period_end,
                    due_date=remittance.due_date,
                    amount_due=amount,
                    paid_elsewhere=_paid_beyond(organisation, key, remittance.paid_amount),
                    return_filed=True,
                    source_type="remittances.remittance",
                    source_ref=str(remittance.public_id),
                    details={
                        "remitter_type": remittance.remitter_type,
                        "components": {
                            field: f"{money(getattr(remittance, field)):.2f}"
                            for field in AGENCY_FIELDS[remittance.agency]
                        },
                        "gross_payroll": f"{money(remittance.gross_payroll):.2f}",
                        "employee_count": remittance.employee_count,
                        "run_count": remittance.run_count,
                    },
                )
            )
    return touched


Builder = Callable[[Any], list[TaxObligation]]

#: Every builder, in order (T06 corporate / provincial registers itself).
BUILDERS: dict[str, Builder] = {"sales_tax": build_sales_tax, "payroll": build_payroll}


def refresh(organisation: Any, kinds: Iterable[str] | None = None) -> list[TaxObligation]:
    """Run the builders (all, or the named ones) for the organisation; the obligations touched."""
    wanted = set(kinds) if kinds is not None else None
    touched: list[TaxObligation] = []
    for name, builder in BUILDERS.items():
        if wanted is None or name in wanted:
            touched.extend(builder(organisation))
    return touched
