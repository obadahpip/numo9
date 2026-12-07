"""Refund events from Stripe (P-05-T04): ``charge.refunded``, ``refund.created``,
``refund.updated`` → the local records, whoever made the refund.

Handlers of the Connect processor (stored once by event id, run once). A refund is matched to its
``OnlinePayment`` by payment intent (or charge) **on the event's connected account**; the
handlers enter the payment's organisation themselves (a practice's account has no organisation of
its own — its sales are in the billing organisation, P-03).

``reconcile(gateway, refund)`` — for one Stripe refund object:

- **known** (its ``re_…`` id is stored, or the metadata names a Numo9 refund whose answer was
  lost) → its status is updated; nothing posts twice;
- **unknown** — made in the **Stripe dashboard** (or the API outside Numo9) → recorded once
  (``source`` dashboard, ``idempotency_key`` ``stripe:<re_…>``) and **posted like any refund**
  (``refunds.post_refund``: Dr AR / Cr Stripe Clearing, the locked-period rule), audited
  ``payments.refund.recorded_from_stripe``; ``charge.refunded`` listing it and the later
  ``refund.updated`` find the same row — it appears once;
- **failed / cancelled** after it was posted (the bank returned it) → the posting is reversed
  (``ledger.services.reverse`` of each credit-refund journal on the first open day), the credit
  is restored and given back to the invoice it came from, ``reversal_entry`` kept, status updated.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from django.db.models import Q
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import (
    ConnectEvent,
    OnlinePayment,
    OnlineRefund,
    RefundReason,
    RefundSource,
    RefundStatus,
)
from .processing import register_handler

logger = logging.getLogger("numo9.payments")
CENT = Decimal("0.01")
UNDONE = (RefundStatus.FAILED, RefundStatus.CANCELED)


def payment_of(gateway: Any, intent: str, charge: str) -> OnlinePayment | None:
    if not intent and not charge:
        return None
    match = Q()
    if intent:
        match |= Q(payment_intent_id=intent)
    if charge:
        match |= Q(charge_id=charge)
    found: OnlinePayment | None = (
        OnlinePayment._base_manager.filter(match, gateway=gateway)
        .select_related("organisation", "gateway")
        .first()
    )
    return found


def _id(value: Any) -> str:
    return str((value.get("id") if isinstance(value, dict) else value) or "")


def _undo(row: OnlineRefund) -> None:
    """Reverse a posted refund that Stripe failed or cancelled (module docstring)."""
    from numo9.ledger.services import reverse
    from numo9.sales.current import open_balance
    from numo9.sales.models import CustomerCredit, CustomerCreditRefund
    from numo9.sales.receipts import apply_credit

    from .refunds import posting_date

    if row.journal_entry_id is None or row.reversal_entry_id is not None:
        return
    payment = row.payment
    posted = payment.d05_payment
    label = f"Stripe {row.stripe_refund_id}"
    day = posting_date(row.organisation)
    reversal = None
    for made in CustomerCreditRefund._base_manager.filter(
        credit__payment_id=getattr(posted, "pk", None), reference__startswith=label
    ).select_related("credit", "journal_entry"):
        if made.journal_entry is None:
            continue
        reversal = reverse(
            made.journal_entry,
            date=day,
            narration=_("Stripe could not refund %(refund)s: the money stayed in Stripe")
            % {"refund": row.stripe_refund_id},
            user=None,
        )
        credit = CustomerCredit._base_manager.select_for_update().get(pk=made.credit_id)
        credit.amount_refunded = max(Decimal("0.00"), Decimal(credit.amount_refunded) - made.amount)
        credit.save(update_fields=["amount_refunded"])
        owed = open_balance(payment.invoice)
        give = min(Decimal(credit.remaining), owed)
        if give > 0:
            apply_credit(credit, payment.invoice, give, None, date=day)
    row.reversal_entry = reversal
    row.save(update_fields=["reversal_entry", "updated_at"])


def reconcile(gateway: Any, refund: dict[str, Any]) -> OnlineRefund | None:
    """Bring the local record of one Stripe refund up to date (module docstring)."""
    from numo9.audit.service import record

    from .models import OnlinePaymentStatus
    from .refunds import post_refund, refunded

    stripe_id = _id(refund)
    if not stripe_id.startswith(("re_", "pyr_")):
        return None
    payment = payment_of(gateway, _id(refund.get("payment_intent")), _id(refund.get("charge")))
    if payment is None:
        logger.info("payments.refund.unknown_payment", extra={"refund": stripe_id})
        return None
    status = str(refund.get("status") or RefundStatus.PENDING)
    status = status if status in RefundStatus.values else RefundStatus.PENDING
    with org_context(payment.organisation):
        row: OnlineRefund | None = (
            OnlineRefund.objects.select_for_update().filter(stripe_refund_id=stripe_id).first()
        )
        ours = str((refund.get("metadata") or {}).get("numo9_refund") or "")
        if row is None and ours:
            row = (
                OnlineRefund.objects.select_for_update()
                .filter(public_id=ours, stripe_refund_id__isnull=True)
                .first()
            )
            if row is not None:
                row.stripe_refund_id = stripe_id
        created = row is None
        if row is None:
            reason = str(refund.get("reason") or "")
            row = OnlineRefund(
                organisation=payment.organisation,
                payment=payment,
                amount=(Decimal(int(refund.get("amount") or 0)) / 100).quantize(CENT),
                currency=str(refund.get("currency") or payment.currency).upper(),
                reason=reason if reason in RefundReason.values else RefundReason.OTHER,
                stripe_refund_id=stripe_id,
                idempotency_key=f"stripe:{stripe_id}",
                source=RefundSource.DASHBOARD,
                status=status,
            )
        row.status = status
        row.failure_message = str(refund.get("failure_reason") or "")[:255]
        row.save()
        if created and status not in UNDONE:
            post_refund(row)
            record(
                "payments.refund.recorded_from_stripe",
                obj=row,
                meta={
                    "payment": str(payment.public_id),
                    "amount": f"{row.amount:.2f}",
                    "stripe_refund": stripe_id,
                },
            )
        elif status in UNDONE:
            _undo(row)
            if (
                payment.status == OnlinePaymentStatus.REFUNDED
                and refunded(payment) < payment.amount
            ):
                payment.status = OnlinePaymentStatus.SUCCEEDED
                payment.save(update_fields=["status", "updated_at"])
    return row


@register_handler("charge.refunded")
def charge_refunded(event: ConnectEvent) -> None:
    charge = event.data_object
    listed = (charge.get("refunds") or {}).get("data") or []
    for refund in listed:
        if isinstance(refund, dict):
            refund.setdefault("charge", charge.get("id"))
            refund.setdefault("payment_intent", charge.get("payment_intent"))
            reconcile(event.gateway, refund)


@register_handler("refund.created", "refund.updated", "charge.refund.updated")
def refund_changed(event: ConnectEvent) -> None:
    reconcile(event.gateway, event.data_object)
