"""Downstream sync on confirmation (G-09-T25) — the "paid" marks outside tax payments.

``on_confirmed(payment)`` — a ``status_updates.AFTER_CONFIRMED`` hook, after posting (so the
obligation's amount paid is current), once per confirmation:

- **N-07 remittance → paid**: a payroll remittance is paid by N-07's own ``mark_paid`` (the
  posting hook, G-09-T17 — it posts the journal and moves the remittance to *paid*, which
  publishes the remittance calendar's ``payroll.remittance.deadline`` event with
  ``calendar_status = paid``). Nothing more is done here; ``remittance_paid(payment)`` reads it.
- **G-03 / G-04 period → paid**: a GST/HST or QST obligation that is fully paid marks its filing
  period ``paid`` (``FilingPeriod.status``; the return can still be marked filed later — G-03's
  filing keeps *paid*). A part payment leaves the period as it is (the obligation shows
  *partly paid*).
- **O-04 deadline → paid**: the hooks of
  ``PAID_HOOKS`` (``hook(obligation, payload)``) run when the obligation becomes paid, with O-04's
  natural key ``<org>:<deadline type>:<registration>:<period start>`` (deadline types
  ``gst_hst_payment``, ``qst_payment``, ``payroll_remittance``, ``corp_instalment``,
  ``corp_balance_due``; an annual filer's GST/HST or QST instalment adds ``:i<n>``) — the O-04
  calendar subscribes (``numo9.deadlines.events.on_obligation_paid`` marks the deadline paid and
  regenerates); ``deadline_key(obligation)`` gives the key for its status resolver.
- **W-01 event**: ``tax_payment.confirmed`` published through W-01's catalogue
  (``numo9.public_api.events.tax_payment_confirmed`` → the transactional outbox), keyed by the
  payment so a replayed confirmation writes it once; delivery (signed webhooks) is W-01's.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import org_context

from .models import ObligationKind, ObligationStatus, TaxObligation, TaxPayment

EVENT_TYPE = "tax_payment.confirmed"
AGGREGATE = "taxpayments.tax_payment"  # W-01 catalogue aggregate

#: O-04's deadline type for each obligation type.
DEADLINE_TYPE: dict[str, str] = {
    ObligationKind.GST_HST: "gst_hst_payment",
    ObligationKind.QST: "qst_payment",
    ObligationKind.PAYROLL_REMITTANCE: "payroll_remittance",
    ObligationKind.CORP_INSTALMENT: "corp_instalment",
    ObligationKind.CORP_BALANCE: "corp_balance_due",
    ObligationKind.PROV_PAYROLL: "prov_payroll",
}

#: In-process subscribers (O-04): ``hook(obligation, payload)`` once an obligation is paid.
PAID_HOOKS: list[Callable[[TaxObligation, dict[str, Any]], Any]] = []


def deadline_key(obligation: TaxObligation) -> str:
    """O-04's natural key of the obligation's payment deadline."""
    found = obligation.registration
    registration = found.public_id if found is not None else "-"
    start = obligation.period_start or obligation.due_date
    key = (
        f"{obligation.organisation.public_id}:{DEADLINE_TYPE[obligation.kind]}:"
        f"{registration}:{start.isoformat()}"
    )
    if obligation.kind == ObligationKind.PAYROLL_REMITTANCE and obligation.agency == "rq":
        key = f"{key}:rq"  # as N-07's own deadline key
    instalment = (obligation.details or {}).get("instalment")
    if instalment and obligation.kind in (ObligationKind.GST_HST, ObligationKind.QST):
        key = f"{key}:i{int(instalment)}"  # an annual filer's instalment (O-04 suffix i1 … i4)
    return key


def payload(payment: TaxPayment, obligation: TaxObligation) -> dict[str, Any]:
    journal = payment.journal
    return {
        "payment": str(payment.public_id),
        "obligation": str(obligation.public_id),
        "kind": obligation.kind,
        "agency": obligation.agency,
        "program_account": obligation.program_account,
        "period_start": obligation.period_start.isoformat() if obligation.period_start else None,
        "period_end": obligation.period_end.isoformat() if obligation.period_end else None,
        "due_date": obligation.due_date.isoformat(),
        "amount": f"{Decimal(payment.amount):.2f}",
        "currency": payment.currency,
        "route": payment.route,
        "confirmation_no": payment.confirmation_no,
        "payment_date": payment.payment_date.isoformat() if payment.payment_date else None,
        "journal_number": journal.number if journal is not None else None,
        "obligation_status": obligation.status,
        "obligation_balance": f"{Decimal(obligation.balance):.2f}",
        "deadline": {
            "natural_key": deadline_key(obligation),
            "type": DEADLINE_TYPE[obligation.kind],
            "status": "paid" if obligation.status == ObligationStatus.PAID else "partly_paid",
        },
    }


def _mark_period_paid(obligation: TaxObligation) -> None:
    from numo9.tax.models import FilingPeriod, PeriodStatus

    FilingPeriod.objects.filter(public_id=obligation.source_ref).exclude(
        status=PeriodStatus.PAID
    ).update(status=PeriodStatus.PAID, attention="")


def remittance_paid(payment: TaxPayment) -> bool:
    """The N-07 remittance of a payroll payment is paid (the remittance calendar's status)."""
    from numo9.remittances.models import Remittance, RemittanceStatus

    with org_context(payment.organisation):
        obligation = payment.obligation
        if obligation.kind != ObligationKind.PAYROLL_REMITTANCE:
            return False
        return Remittance.objects.filter(
            public_id=obligation.source_ref, status=RemittanceStatus.PAID
        ).exists()


def on_confirmed(payment: TaxPayment) -> None:
    """``AFTER_CONFIRMED`` hook (module docstring)."""
    from numo9.public_api.events import tax_payment_confirmed

    with org_context(payment.organisation), transaction.atomic():
        current: TaxPayment = TaxPayment.objects.select_related("journal").get(pk=payment.pk)
        obligation: TaxObligation = TaxObligation.objects.select_related("registration").get(
            pk=current.obligation_id
        )
        paid = obligation.status == ObligationStatus.PAID
        instalment = bool((obligation.details or {}).get("instalment"))
        if (
            paid
            and not instalment  # an annual filer's instalment doesn't pay the period's return
            and obligation.kind in (ObligationKind.GST_HST, ObligationKind.QST)
        ):
            _mark_period_paid(obligation)
        body = payload(current, obligation)
        # The public webhook contract is W-01's catalogue entry (documented in the OpenAPI
        # webhooks section); the richer ``body`` stays for the in-process O-04 hooks.
        tax_payment_confirmed(
            current.organisation,
            tax_payment_id=str(current.public_id),
            obligation=str(obligation.public_id),
            amount=current.amount,
            route=current.route,
            confirmed_at=current.confirmed_at or timezone.now(),
            period_start=obligation.period_start,
            period_end=obligation.period_end,
            currency=current.currency,
            confirmation=current.confirmation_no or "",
            detail=body,
        )
        if paid:
            for hook in list(PAID_HOOKS):
                hook(obligation, body)
