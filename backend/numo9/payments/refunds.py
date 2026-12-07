"""Refunds of online payments (P-05-T03): limits, permission, Stripe refund, posting.

``refundable(payment)`` — what can still be refunded: the amount captured less every refund not
failed or cancelled (refunds made in the Stripe dashboard included, P-05-T04) and less what a lost
dispute took back (P-05-T05).

``check(payment, amount, user)`` — the rules, each an explicit refusal (A-07 catalogue):

- a pre-authorized debit **still processing** can't be refunded (``payments.refund.processing``,
  409): it hasn't cleared — wait, or let it fail;
- only a succeeded payment can (``payments.refund.not_refundable``, 409), and not while a dispute
  is open on it (``payments.refund.disputed``, 409: the card network holds the money);
- ``0 < amount ≤ refundable`` (``payments.refund.over_remaining``, 400, naming what's left);
- permission ``payments.refund`` (403 ``permission.denied``) and the **A-03 approval limit** for
  online refunds when the organisation has set refund limits (``approval.limit_exceeded`` /
  ``approval.no_limit``, 403 naming who can approve it). An organisation without any refund limit
  relies on the permission alone (the limits are opt-in, like every A-03 document type's
  settings screen).

``preview(payment, amount, user)`` — the posting before anything happens (the dialog, P-05-T08):
its date (``posting_date``), the lines, the invoice's balance after and the locked-period note.

``refund(payment, amount, user, reason=…, note=…)`` — under a lock of the payment: the rules,
then a Stripe refund of the payment intent on the connected account with the idempotency key
``numo9-refund-<payment>:<request key>`` — the key the refund dialog generates when it opens, so
a double click, a retry or a lost answer refunds once and returns the same ``OnlineRefund``
(without one: ``<payment>:<refunded so far>:<amount>``) — then the posting:

**Posting — the payment's posting reversed exactly** (Dr Accounts receivable / Cr Stripe Clearing
for the amount, the customer named on the AR line), through the D-06 credit-refund path
(``sales.receipts.refund_credit``): money the payment left as the customer's credit (an
overpayment) is refunded from that credit first; the rest is taken back from the invoice the
payment paid (the allocation is reduced — the invoice owes it again unless a credit note is
issued) and becomes a credit refunded at once, so the payment can never allocate that money a
second time. **Locked period**: the refund is dated today — or, when today is on or before the
AR / bank lock date, the first open day after it — and when the payment's own date is locked the
journal carries a reference to it ("Refund of Stripe pi_… paid 2026-11-12 — that period is
locked"). The refund row keeps the journal, the date and the reference; the payment becomes
``refunded`` once fully refunded. Audited ``payments.refund.created``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Sum
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.i18n.errors import CatalogueError, api_error, define
from numo9.tenancy.context import org_context

from .gateway import gateway_for
from .models import (
    NEEDS_RESPONSE,
    DisputeStatus,
    OnlinePayment,
    OnlinePaymentStatus,
    OnlineRefund,
    PaymentDispute,
    RefundReason,
    RefundSource,
    RefundStatus,
)

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
LIVE = (RefundStatus.PENDING, RefundStatus.REQUIRES_ACTION, RefundStatus.SUCCEEDED)
REFUND_PERMISSION = "payments.refund"
CLEARED = (OnlinePaymentStatus.SUCCEEDED, OnlinePaymentStatus.REFUNDED)

PROCESSING = define(
    "payments.refund.processing",
    gettext_lazy(
        "This pre-authorized debit is still processing, so it can't be refunded yet. Wait until "
        "it clears (or fails — then nothing needs refunding)."
    ),
    409,
)
NOT_REFUNDABLE = define(
    "payments.refund.not_refundable",
    gettext_lazy("Only a payment that went through can be refunded; this one is %(status)s."),
    409,
)
DISPUTED = define(
    "payments.refund.disputed",
    gettext_lazy(
        "This payment is disputed: the card network holds the money until the dispute closes. "
        "Respond to the dispute instead of refunding."
    ),
    409,
)
OVER_REMAINING = define(
    "payments.refund.over_remaining",
    gettext_lazy("Refund between 0.01 and %(left)s — what this payment has left to refund."),
)


def refunded(payment: OnlinePayment) -> Decimal:
    total = OnlineRefund.objects.filter(payment=payment, status__in=LIVE).aggregate(
        total=Sum("amount")
    )["total"]
    return Decimal(total or 0).quantize(CENT)


def taken_back(payment: OnlinePayment) -> Decimal:
    """What lost disputes took back from the payment (not reinstated), P-05-T05."""
    from numo9.sales.models import CustomerCreditRefund

    entries = PaymentDispute.objects.filter(
        payment=payment, loss_entry__isnull=False, reinstate_entry__isnull=True
    ).values("loss_entry")
    total = CustomerCreditRefund._base_manager.filter(journal_entry__in=entries).aggregate(
        total=Sum("amount")
    )["total"]
    return Decimal(total or 0).quantize(CENT)


def refundable(payment: OnlinePayment) -> Decimal:
    if payment.status not in CLEARED and payment.status != OnlinePaymentStatus.DISPUTED:
        return ZERO
    return max(ZERO, Decimal(payment.amount) - refunded(payment) - taken_back(payment))


def _open_dispute(payment: OnlinePayment) -> bool:
    return PaymentDispute.objects.filter(
        payment=payment,
        status__in=(
            *NEEDS_RESPONSE,
            DisputeStatus.UNDER_REVIEW,
            DisputeStatus.WARNING_UNDER_REVIEW,
        ),
    ).exists()


def refund_limits_set(organisation: Any) -> bool:
    from numo9.rbac.models import ApprovalDocumentType, ApprovalLimit

    return ApprovalLimit.objects.filter(
        doc_type=ApprovalDocumentType.REFUND, deleted_at__isnull=True
    ).exists()


def check(payment: OnlinePayment, amount: Decimal, user: Any) -> Decimal:
    """The rules (module docstring); returns the amount, rounded to the cent."""
    from numo9.i18n import errors
    from numo9.rbac.approvals import assert_can_approve
    from numo9.rbac.models import ApprovalDocumentType
    from numo9.rbac.resolver import has_perm

    organisation = payment.organisation
    if user is not None and not has_perm(user, organisation, REFUND_PERMISSION):
        raise api_error(errors.PERMISSION_DENIED, action=_("refund online payments"))
    if payment.status == OnlinePaymentStatus.PROCESSING:
        raise CatalogueError(PROCESSING)
    if payment.status not in CLEARED:
        raise CatalogueError(
            NOT_REFUNDABLE, status=str(OnlinePaymentStatus(payment.status).label).lower()
        )
    if _open_dispute(payment):
        raise CatalogueError(DISPUTED)
    value = Decimal(amount).quantize(CENT)
    left = refundable(payment)
    if value <= ZERO or value > left:
        error = CatalogueError(OVER_REMAINING, left=f"{left:.2f}")
        error.extra = {"refundable": f"{left:.2f}"}
        raise error
    if user is not None and refund_limits_set(organisation):
        assert_can_approve(user, ApprovalDocumentType.REFUND, value, organisation=organisation)
    return value


def posting_date(organisation: Any, user: Any = None, day: dt.date | None = None) -> dt.date:
    """Today (the organisation's), or the first day after the AR / bank lock dates."""
    from numo9.contacts.models import organisation_today
    from numo9.orgsettings.locks import check_lock
    from numo9.orgsettings.models import LockModule

    day = day or organisation_today(organisation)
    for _round in range(5):
        moved = False
        for module in (LockModule.AR, LockModule.BANK):
            violation = check_lock(organisation, module, day, user)
            if violation is not None:
                day = violation.date + dt.timedelta(days=1)
                moved = True
        if not moved:
            break
    return day


def locked_reference(payment: OnlinePayment, user: Any = None) -> str:
    """The note naming the original payment when its period is locked (A-05), else ""."""
    from numo9.orgsettings.locks import check_lock
    from numo9.orgsettings.models import LockModule

    posted = payment.d05_payment
    if posted is None:
        return ""
    if check_lock(payment.organisation, LockModule.AR, posted.date, user) is None:
        return ""
    return _("Refund of Stripe %(intent)s paid %(date)s — that period is locked") % {
        "intent": payment.payment_intent_id,
        "date": posted.date.isoformat(),
    }


def _invoice_balance_after(payment: OnlinePayment, amount: Decimal) -> Decimal:
    from numo9.sales.current import open_balance

    credit = _credit_left(payment)
    from_invoice = max(ZERO, amount - credit)
    return open_balance(payment.invoice) + from_invoice


def _credit_left(payment: OnlinePayment) -> Decimal:
    from numo9.sales.models import CustomerCredit

    posted = payment.d05_payment
    if posted is None:
        return ZERO
    credits = CustomerCredit._base_manager.filter(payment_id=posted.pk, deleted_at__isnull=True)
    return sum((Decimal(c.remaining) for c in credits), ZERO)


def preview(payment: OnlinePayment, amount: Decimal, user: Any = None) -> dict[str, Any]:
    """The posting a refund of ``amount`` would make (module docstring)."""
    from .invoice_payments import clearing_of

    with org_context(payment.organisation):
        value = Decimal(amount).quantize(CENT)
        clearing = clearing_of(payment)
        contact = payment.invoice.contact
        from numo9.sales.receipts import ar_account

        ar = ar_account()
        return {
            "date": posting_date(payment.organisation, user).isoformat(),
            "lines": [
                {
                    "account": f"{ar.code} {ar.name}",
                    "contact": contact.display_name,
                    "debit": f"{value:.2f}",
                    "credit": "0.00",
                },
                {
                    "account": f"{clearing.gl_account.code} {clearing.display_name}",
                    "contact": "",
                    "debit": "0.00",
                    "credit": f"{value:.2f}",
                },
            ],
            "invoice_balance_after": f"{_invoice_balance_after(payment, value):.2f}",
            "reference": locked_reference(payment, user),
            "refundable": f"{refundable(payment):.2f}",
        }


def _free_from_invoice(payment: OnlinePayment, amount: Decimal, user: Any) -> Any:
    """Take ``amount`` back from the invoice the payment paid and keep it as the customer's credit
    (refunded at once by the caller)."""
    from numo9.sales.models import CreditSource, CustomerCredit, PaymentAllocation
    from numo9.sales.payment_changes import reallocate_payment, unallocate_payment

    posted = payment.d05_payment
    if posted is None:
        raise ValueError("the online payment has no customer payment to reverse")
    left = amount
    allocations = PaymentAllocation._base_manager.filter(
        payment_id=posted.pk, reversed_at__isnull=True
    ).order_by("-id")
    reason = _("Online refund")
    for allocation in allocations:
        if left <= ZERO:
            break
        taken = min(left, Decimal(allocation.amount))
        keep = Decimal(allocation.amount) - taken
        if keep > ZERO:
            reallocate_payment(allocation, [(allocation.invoice, keep)], user, reason=reason)
        else:
            unallocate_payment(allocation, user, reason=reason)
        left -= taken
    freed = amount - left
    credit = CustomerCredit(
        organisation=posted.organisation,
        contact=posted.contact,
        source=CreditSource.OVERPAYMENT,
        payment=posted,
        date=posted.date,
        amount=freed,
        currency=posted.currency,
        exchange_rate=posted.exchange_rate,
    )
    credit.save()
    return credit


def post_refund(row: OnlineRefund, user: Any = None) -> OnlineRefund:
    """Post the refund (module docstring). Call in the organisation's context and transaction."""
    from numo9.sales.models import CustomerCredit
    from numo9.sales.receipts import refund_credit

    from .invoice_payments import clearing_of

    if row.journal_entry_id is not None:
        return row
    payment = row.payment
    posted = payment.d05_payment
    if posted is None:
        raise ValueError("the online payment has no customer payment to reverse")
    clearing = clearing_of(payment)
    day = posting_date(payment.organisation, user)
    reference = locked_reference(payment, user)
    label = row.stripe_refund_id or str(row.public_id)
    text = f"Stripe {label}" + (f" — {reference}" if reference else "")
    override = _("Refund of an online payment from Stripe Clearing")
    entries = []
    left = Decimal(row.amount)
    credits = CustomerCredit._base_manager.filter(
        payment_id=posted.pk, deleted_at__isnull=True
    ).order_by("id")
    for credit in credits:
        take = min(left, Decimal(credit.remaining))
        if take <= ZERO:
            continue
        made = refund_credit(
            credit, clearing, day, take, user, reference=text, override_reason=override
        )
        entries.append(made.journal_entry)
        left -= take
    if left > ZERO:
        credit = _free_from_invoice(payment, left, user)
        made = refund_credit(
            credit, clearing, day, left, user, reference=text, override_reason=override
        )
        entries.append(made.journal_entry)
    row.journal_entry = entries[-1] if entries else None
    row.posted_on = day
    row.reference = reference[:255]
    row.save(update_fields=["journal_entry", "posted_on", "reference", "updated_at"])
    if refunded(payment) >= Decimal(payment.amount):
        payment.status = OnlinePaymentStatus.REFUNDED
        payment.save(update_fields=["status", "updated_at"])
    return row


def refund(
    payment: OnlinePayment,
    amount: Decimal,
    user: Any,
    *,
    reason: str = RefundReason.REQUESTED,
    note: str = "",
    request_key: str = "",
) -> OnlineRefund:
    """Refund ``amount`` of ``payment`` in Stripe and post it (module docstring)."""
    from numo9.audit.service import record

    if reason not in RefundReason.values:
        reason = RefundReason.OTHER
    organisation = payment.organisation
    with org_context(organisation), transaction.atomic():
        locked = (
            OnlinePayment.objects.select_for_update(of=("self",))
            .select_related("gateway", "invoice", "d05_payment")
            .get(pk=payment.pk)
        )
        request = "".join(ch for ch in (request_key or "") if ch.isalnum() or ch == "-")[:64]
        if request:
            existing: OnlineRefund | None = OnlineRefund.objects.filter(
                idempotency_key=f"{locked.public_id}:{request}"
            ).first()
            if existing is not None:
                return existing  # the same dialog submitted twice: one refund
        value = check(locked, amount, user)
        key = (
            f"{locked.public_id}:{request}"
            if request
            else f"{locked.public_id}:{refunded(locked):.2f}:{value:.2f}"
        )
        same: OnlineRefund | None = OnlineRefund.objects.filter(idempotency_key=key).first()
        if same is not None:
            return same
        row: OnlineRefund = OnlineRefund.objects.create(
            organisation=organisation,
            payment=locked,
            amount=value,
            currency=locked.currency,
            reason=reason,
            note=" ".join((note or "").split())[:255],
            idempotency_key=key,
            source=RefundSource.NUMO9,
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        made = gateway_for(locked.gateway).create_refund(
            locked.gateway.stripe_account_id,
            payment_intent=locked.payment_intent_id,
            amount=int((value * 100).to_integral_value()),
            reason=reason if reason != RefundReason.OTHER else "",
            metadata={
                "numo9_org": str(organisation.public_id),
                "numo9_payment": str(locked.public_id),
                "numo9_refund": str(row.public_id),
            },
            idempotency_key=f"numo9-refund-{key}",
        )
        row.stripe_refund_id = str(made.get("id") or "") or None
        status = str(made.get("status") or RefundStatus.PENDING)
        row.status = status if status in RefundStatus.values else RefundStatus.PENDING
        row.save(update_fields=["stripe_refund_id", "status", "updated_at"])
        post_refund(row, user)
        record(
            "payments.refund.created",
            obj=row,
            meta={
                "payment": str(locked.public_id),
                "amount": f"{value:.2f}",
                "reason": reason,
                "stripe_refund": row.stripe_refund_id or "",
                "journal": getattr(row.journal_entry, "number", ""),
                "reference": row.reference,
            },
            actor=user,
        )
        return row
