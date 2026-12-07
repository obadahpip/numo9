"""Card disputes from Stripe (P-05-T05): ``charge.dispute.created / updated / closed``.

Handlers of the Connect processor (stored once, run once), in the disputed payment's
organisation (matched by payment intent or charge on the event's connected account — a practice's
sale is in its billing organisation, P-03):

- **created / updated** → the ``PaymentDispute`` (one per ``dp_…``, whatever arrives first):
  amount, reason, Stripe's status, the response deadline (``evidence_details.due_by``); an event
  older than the last one applied changes nothing; the payment shows ``disputed``. Nothing is
  posted while it is open (Stripe holds the money; the Stripe balance reconciliation shows it).
- **closed lost** → **reversal + fee**, once (``loss_entry``), on the first open day (A-05):
  Dr Accounts receivable (the customer) for the disputed amount still on the payment (never what
  was already refunded) / Dr the processing-fees account (the gateway's mapping, else template row
  6040) for the dispute fee / Cr Stripe Clearing. The sub-ledger follows the refund path: the
  amount is taken back from the invoice (it owes it again) as a customer credit consumed by the
  dispute (a ``CustomerCreditRefund`` on the same journal), so it can't be allocated twice. The
  fee is Stripe's (the dispute's balance transactions), else ``NUMO9_STRIPE_DISPUTE_FEE``
  (15.00 CAD).
- **closed won** → the payment stands; if a loss had been posted it is **reinstated**
  (``reinstate_entry`` reverses it and the credit goes back to the invoice). Payment back to
  ``succeeded`` (or ``refunded`` when fully refunded).

Closing tells the organisation's owners and admins (``payments.dispute.closed``: won or lost, the
amount, the fee). Answering in time is P-05-T06 (evidence) and P-05-T09 (the reminder).
"""

from __future__ import annotations

import datetime as dt
import logging
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text
from numo9.tenancy.context import org_context

from .models import (
    ConnectEvent,
    DisputeOutcome,
    DisputeStatus,
    OnlinePayment,
    OnlinePaymentStatus,
    PaymentDispute,
)
from .processing import register_handler

logger = logging.getLogger("numo9.payments")
CENT = Decimal("0.01")
ZERO = Decimal("0.00")
SOURCE_TYPE = "payments.dispute"
CLOSED_EVENT = "payments.dispute.closed"

register_event(CLOSED_EVENT, NotificationCategory.BILLING, title_key="notifications.dispute.closed")
register_text(
    "notifications.dispute.closed",
    gettext_lazy("Dispute %(outcome)s: %(customer)s, %(amount)s"),
    gettext_lazy("The card dispute on %(invoice)s (%(amount)s) closed: %(outcome)s. %(books)s"),
)


def default_fee() -> Decimal:
    return Decimal(str(getattr(settings, "NUMO9_STRIPE_DISPUTE_FEE", "15.00"))).quantize(CENT)


def _id(value: Any) -> str:
    return str((value.get("id") if isinstance(value, dict) else value) or "")


def payment_of(gateway: Any, dispute: dict[str, Any]) -> OnlinePayment | None:
    intent, charge = _id(dispute.get("payment_intent")), _id(dispute.get("charge"))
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


def _due(dispute: dict[str, Any]) -> dt.datetime | None:
    stamp = (dispute.get("evidence_details") or {}).get("due_by")
    try:
        return dt.datetime.fromtimestamp(int(stamp), tz=dt.UTC) if stamp else None
    except (TypeError, ValueError, OverflowError):
        return None


def fee_of(dispute: dict[str, Any]) -> Decimal:
    """Stripe's dispute fee from the dispute's balance transactions, else the setting's."""
    total = 0
    found = False
    for txn in dispute.get("balance_transactions") or []:
        if isinstance(txn, dict) and txn.get("fee") is not None:
            total += int(txn.get("fee") or 0)
            found = True
    return (Decimal(total) / 100).quantize(CENT) if found else default_fee()


def record(gateway: Any, dispute: dict[str, Any], event: ConnectEvent) -> PaymentDispute | None:
    """Create or update the dispute from a Stripe dispute object (module docstring)."""
    dispute_id = _id(dispute)
    if not dispute_id.startswith(("dp_", "du_")):
        return None
    payment = payment_of(gateway, dispute)
    if payment is None:
        logger.info("payments.dispute.unknown_payment", extra={"dispute": dispute_id})
        return None
    status = str(dispute.get("status") or DisputeStatus.NEEDS_RESPONSE)
    status = status if status in DisputeStatus.values else DisputeStatus.NEEDS_RESPONSE
    with org_context(payment.organisation):
        row: PaymentDispute | None = (
            PaymentDispute.objects.select_for_update().filter(stripe_dispute_id=dispute_id).first()
        )
        if row is None:
            row = PaymentDispute(
                organisation=payment.organisation,
                payment=payment,
                stripe_dispute_id=dispute_id,
                amount=(Decimal(int(dispute.get("amount") or 0)) / 100).quantize(CENT),
            )
        elif row.stripe_event_created and event.stripe_created < row.stripe_event_created:
            logger.info("payments.dispute.out_of_order", extra={"event": event.event_id})
            return row
        row.charge_id = _id(dispute.get("charge"))[:64]
        row.reason = str(dispute.get("reason") or "")[:40]
        row.currency = str(dispute.get("currency") or payment.currency).upper()
        row.status = status
        row.evidence_due_by = _due(dispute) or row.evidence_due_by
        row.stripe_event_created = event.stripe_created
        row.save()
        if payment.status == OnlinePaymentStatus.SUCCEEDED:
            payment.status = OnlinePaymentStatus.DISPUTED
            payment.save(update_fields=["status", "updated_at"])
    return row


def _fee_account(payment: OnlinePayment) -> Any:
    from .accounts import fee_account_of

    gateway = payment.gateway
    return gateway.fee_account if gateway.fee_account_id else fee_account_of(payment.organisation)


def post_loss(row: PaymentDispute, fee: Decimal) -> None:
    """Reversal + fee of a lost dispute, once (module docstring)."""
    from numo9.ledger.models import JournalType
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec
    from numo9.orgsettings.models import LockModule
    from numo9.sales.models import CustomerCreditRefund
    from numo9.sales.receipts import ar_account

    from .invoice_payments import clearing_of
    from .refunds import _free_from_invoice, posting_date, refundable

    if row.loss_entry_id is not None:
        return
    payment = row.payment
    posted = payment.d05_payment
    if posted is None:
        return
    amount = min(Decimal(row.amount), refundable(payment))
    clearing = clearing_of(payment).gl_account
    day = posting_date(payment.organisation)
    label = _("Card dispute %(dispute)s lost") % {"dispute": row.stripe_dispute_id}
    lines = []
    credit = None
    if amount > ZERO:
        credit = _free_from_invoice(payment, amount, None)
        lines.append(
            LineSpec(ar_account(), debit=amount, contact=posted.contact, description=label)
        )
    if fee > ZERO:
        lines.append(LineSpec(_fee_account(payment), debit=fee, description=_("Dispute fee")))
    if not lines:
        return
    lines.append(LineSpec(clearing, credit=amount + fee, description=label))
    entry = post_journal(
        JournalSpec(
            date=day,
            type=JournalType.PAYMENT,
            narration=label,
            source_type=SOURCE_TYPE,
            source_id=str(row.public_id),
            lines=lines,
        ),
        organisation=payment.organisation,
        user=None,
        module=LockModule.AR,
        override_reason=_("Card dispute lost: Stripe took the money back from the balance"),
    )
    if credit is not None:
        CustomerCreditRefund(
            organisation=payment.organisation,
            credit=credit,
            bank_account=clearing_of(payment),
            date=day,
            amount=amount,
            reference=label[:255],
            journal_entry=entry,
        ).save()
        credit.amount_refunded = Decimal(credit.amount_refunded) + amount
        credit.save(update_fields=["amount_refunded"])
    row.loss_entry = entry
    row.save(update_fields=["loss_entry", "updated_at"])


def reinstate(row: PaymentDispute) -> None:
    """A loss posted, then won: reverse it and give the credit back to the invoice."""
    from numo9.ledger.services import reverse
    from numo9.sales.current import open_balance
    from numo9.sales.models import CustomerCredit, CustomerCreditRefund
    from numo9.sales.receipts import apply_credit

    from .refunds import posting_date

    if row.loss_entry is None or row.reinstate_entry_id is not None:
        return
    payment = row.payment
    day = posting_date(payment.organisation)
    entry = reverse(
        row.loss_entry,
        date=day,
        narration=_("Card dispute %(dispute)s won: reinstated")
        % {"dispute": row.stripe_dispute_id},
        user=None,
    )
    made = CustomerCreditRefund._base_manager.filter(journal_entry=row.loss_entry).first()
    if made is not None:
        credit = CustomerCredit._base_manager.select_for_update().get(pk=made.credit_id)
        credit.amount_refunded = max(ZERO, Decimal(credit.amount_refunded) - made.amount)
        credit.save(update_fields=["amount_refunded"])
        give = min(Decimal(credit.remaining), open_balance(payment.invoice))
        if give > ZERO:
            apply_credit(credit, payment.invoice, give, None, date=day)
    row.reinstate_entry = entry
    row.save(update_fields=["reinstate_entry", "updated_at"])


def _tell(row: PaymentDispute) -> None:
    from numo9.notifications.services import notify
    from numo9.sales.current import current_number

    from .handlers import recipients

    payment = row.payment
    lost = row.outcome == DisputeOutcome.LOST
    books = (
        _("Posted: the payment reversed and the %(fee)s fee recorded.") % {"fee": f"{row.fee:.2f}"}
        if lost
        else _("The payment stands; nothing more to do.")
    )
    notify(
        CLOSED_EVENT,
        recipients(payment.organisation),
        params={
            "outcome": str(DisputeOutcome(row.outcome).label).lower(),
            "customer": payment.invoice.contact.display_name,
            "invoice": current_number(payment.invoice),
            "amount": f"{row.amount:.2f} {row.currency}",
            "books": books,
        },
        link=f"/o/{payment.organisation.public_id}/sales/refunds-disputes/disputes/{row.public_id}",
        organisation=payment.organisation,
    )


def close(row: PaymentDispute, dispute: dict[str, Any]) -> None:
    """The dispute closed: won or lost (module docstring)."""
    from .refunds import refundable

    payment = row.payment
    status = row.status
    outcome = (
        DisputeOutcome.LOST
        if status == DisputeStatus.LOST
        else DisputeOutcome.WON
        if status in (DisputeStatus.WON, DisputeStatus.WARNING_CLOSED)
        else ""
    )
    if not outcome or row.outcome == outcome:
        return
    row.outcome = outcome
    row.closed_at = timezone.now()
    if outcome == DisputeOutcome.LOST:
        row.fee = fee_of(dispute)
        row.save(update_fields=["outcome", "closed_at", "fee", "updated_at"])
        post_loss(row, row.fee)
        payment.status = OnlinePaymentStatus.REFUNDED
    else:
        row.save(update_fields=["outcome", "closed_at", "updated_at"])
        reinstate(row)
        payment.status = (
            OnlinePaymentStatus.SUCCEEDED
            if refundable(payment) > ZERO
            else OnlinePaymentStatus.REFUNDED
        )
    payment.save(update_fields=["status", "updated_at"])
    _tell(row)


@register_handler("charge.dispute.created", "charge.dispute.updated")
def dispute_changed(event: ConnectEvent) -> None:
    record(event.gateway, event.data_object, event)


@register_handler("charge.dispute.closed")
def dispute_closed(event: ConnectEvent) -> None:
    row = record(event.gateway, event.data_object, event)
    if row is None:
        return
    with org_context(row.organisation):
        close(row, event.data_object)
