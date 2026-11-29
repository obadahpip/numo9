"""Payment batches (E-06-T11 services): building a batch, issuing its cheques, sending its EFT
file, cancelling it — the steps the batch builder and the API take, on top of bill payment
posting (``bill_payments``, E-06-T02), the CPA 005 file (``cpa005``, E-06-T04) and the cheque
register (``cheques``, E-06-T06/T08).

- ``candidates(bank_account, method)`` — the bills a batch can pay: posted and owing money
  (Awaiting payment / Partially paid), oldest due first, with what is owed and — for EFT — why a
  supplier can't be paid (no bank details; such bills are listed but excluded);
- ``build(bank_account, method, payment_date, plan, user, reference=, batch=)`` — a draft batch
  with one pending payment per bill (``plan`` = ``[(bill, amount, discount)]``; amount + discount
  ≤ what the bill owes; EFT payees need bank details). Re-building a draft replaces its payments.
  An EFT batch takes the bank account's clearing account (originator settings) as its own;
- ``issue_cheques(batch, user)`` — a cheque batch: post its payments, then one cheque per
  supplier (the next numbers of the bank account) for that supplier's payments; *File ready*;
- ``mark_sent(batch, user)`` — the EFT file was uploaded to the bank: *Sent to the bank*;
- ``cancel(batch, user, reason)`` — every payment voided (posted ones reversed) and its cheques
  voided; the file number is free again. A confirmed batch can't be cancelled.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.audit import service as audit
from numo9.tenancy.context import org_context

from . import bill_payments, cheques
from .bill_payments import ZERO, PaymentRefused, _money, _person, _refuse
from .models import (
    Bill,
    BillPaymentStatus,
    ChequeStatus,
    PaymentBatch,
    PaymentBatchStatus,
    PaymentMethod,
)
from .originators import eft_exclusion, originator_for

#: ``[(bill, amount, discount)]`` — a discount of ``None``: worked out when the payment posts
#: (the payment term's window, E-07-T04).
Plan = Iterable[tuple[Bill, Decimal, Decimal | None]]
#: bill pk → (``apply`` / ``skip``, reason, amount or None): the discount overrides (E-07-T06).
Overrides = dict[int, tuple[str, str, Decimal | None]]


def candidates(bank_account: Any, method: str) -> list[dict[str, Any]]:
    """The bills a batch can pay (module docstring), as rows for the builder."""
    rows = (
        Bill.objects.filter(status__in=bill_payments.OPEN_BILL, deleted_at__isnull=True)
        .select_related("contact", "terms")
        .order_by("due_date", "date", "pk")
    )
    excluded: dict[int, str | None] = {}
    found = []
    for bill in rows:
        owed = _money(bill.amount_due)
        if owed <= ZERO:
            continue
        if method == PaymentMethod.EFT and bill.contact_id not in excluded:
            excluded[bill.contact_id] = eft_exclusion(bill.contact)
        found.append(
            {
                "bill": bill,
                "amount_due": owed,
                "excluded": excluded.get(bill.contact_id) if method == PaymentMethod.EFT else None,
            }
        )
    return found


def build(
    bank_account: Any,
    method: str,
    payment_date: dt.date,
    plan: Plan,
    user: Any = None,
    *,
    reference: str = "",
    batch: PaymentBatch | None = None,
    overrides: Overrides | None = None,
) -> PaymentBatch:
    """A draft batch with one pending payment per bill (module docstring); ``overrides`` apply
    or skip a bill's early-payment discount with a reason (E-07-T06)."""
    person = _person(user)
    wanted = [
        (bill, _money(amount), None if discount is None else _money(discount))
        for bill, amount, discount in plan
    ]
    if method not in PaymentMethod.values:
        raise _refuse(_("Choose EFT, cheque or bank payment."), "purchases.batch.method")
    if not wanted:
        raise _refuse(_("Add at least one bill to the batch."), "purchases.batch.empty")
    if len({bill.pk for bill, _a, _d in wanted}) != len(wanted):
        raise _refuse(_("Each bill appears once in a batch."), "purchases.batch.repeated_bill")
    organisation = bank_account.organisation
    with org_context(organisation), transaction.atomic():
        if batch is None:
            batch = PaymentBatch(organisation=organisation, created_by=person)
        else:
            batch = PaymentBatch._base_manager.select_for_update().get(pk=batch.pk)
            if batch.status != PaymentBatchStatus.DRAFT:
                raise _refuse(_("Only a draft batch can be changed."), "purchases.batch.not_draft")
            if batch.payments.exclude(status=BillPaymentStatus.PENDING).exists():
                raise _refuse(
                    _("This batch's payments are posted: cancel it instead."),
                    "purchases.batch.not_draft",
                )
            batch.payments.all().delete()
        batch.bank_account = bank_account
        batch.method = method
        batch.payment_date = payment_date
        batch.reference = " ".join((reference or "").split())[:100]
        settings = originator_for(bank_account) if method == PaymentMethod.EFT else None
        batch.clearing_account = settings.eft_clearing_account if settings else None
        batch.save()
        for bill, amount, discount in wanted:
            if bill.status not in bill_payments.OPEN_BILL or bill.deleted_at is not None:
                raise _refuse(
                    _("%(bill)s isn't an approved bill awaiting payment."),
                    "purchases.payment.bill_not_open",
                    bill=str(bill),
                )
            owed = _money(bill.amount_due)
            expected = (
                bill_payments.auto_discount(bill, amount, payment_date)
                if discount is None
                else discount
            )
            if amount + expected > owed:
                raise _refuse(
                    _("%(bill)s has %(owed)s open: the payment settles %(amount)s."),
                    "purchases.payment.over_bill",
                    bill=str(bill),
                    owed=f"{owed:.2f}",
                    amount=f"{amount + expected:.2f}",
                )
            if method == PaymentMethod.EFT:
                why = eft_exclusion(bill.contact)
                if why:
                    raise _refuse(
                        _("%(supplier)s can't be paid by EFT: %(why)s"),
                        "purchases.eft.no_bank_details",
                        supplier=bill.contact.display_name,
                        why=why,
                    )
            row = bill_payments.record_payment(
                bill,
                bank_account,
                payment_date,
                amount,
                person,
                discount=discount,
                method=method,
                reference=batch.reference,
                batch=batch,
            )
            if overrides and bill.pk in overrides:
                mode, why, value = overrides[bill.pk]
                bill_payments.override_discount(row, mode, person, reason=why, amount=value)
        batch.recalculate()
        batch.save(update_fields=["total", "updated_at"])
        return batch


def issue_cheques(batch: PaymentBatch, user: Any = None) -> PaymentBatch:
    """Post a cheque batch and issue one cheque per supplier (module docstring)."""
    person = _person(user)
    with org_context(batch.organisation), transaction.atomic():
        locked = PaymentBatch._base_manager.select_for_update().get(pk=batch.pk)
        if locked.method != PaymentMethod.CHEQUE or locked.status != PaymentBatchStatus.DRAFT:
            raise _refuse(
                _("Only a draft cheque batch issues cheques."), "purchases.batch.not_draft_cheque"
            )
        bill_payments.post_batch(locked, person)
        by_supplier: dict[Any, list[Any]] = defaultdict(list)
        rows = locked.payments.filter(status=BillPaymentStatus.POSTED, cheque__isnull=True)
        for row in rows.select_related("contact").order_by("contact__display_name", "pk"):
            by_supplier[row.contact].append(row)
        for supplier, payments in by_supplier.items():
            cheques.issue(
                locked.bank_account,
                supplier,
                sum((Decimal(p.amount) for p in payments), ZERO),
                locked.payment_date,
                payments=payments,
                batch=locked,
                memo=" ".join(p.bill.number for p in payments if p.bill.number)[:200],
                user=person,
            )
        locked.refresh_from_db()
        locked.status = PaymentBatchStatus.GENERATED
        locked.generated_at = timezone.now()
        locked.save()
        audit.record(
            "purchases.payment_batch.cheques_issued",
            obj=locked,
            changes={"status": [PaymentBatchStatus.DRAFT, PaymentBatchStatus.GENERATED]},
            meta={"cheques": len(by_supplier), "total": f"{locked.total:.2f}"},
            actor=person,
        )
        return locked


def post_bank_batch(batch: PaymentBatch, user: Any = None) -> PaymentBatch:
    """A batch paid by bank payments (no file, no cheques): post and confirm in one go."""
    with org_context(batch.organisation), transaction.atomic():
        if batch.method != PaymentMethod.BANK:
            raise _refuse(
                _("EFT batches make a file and cheque batches issue cheques."),
                "purchases.batch.not_bank",
            )
        bill_payments.post_batch(batch, user)
        return bill_payments.confirm_batch(batch, user)


def mark_sent(batch: PaymentBatch, user: Any = None) -> PaymentBatch:
    """The EFT file went to the bank (module docstring)."""
    person = _person(user)
    with org_context(batch.organisation), transaction.atomic():
        locked = PaymentBatch._base_manager.select_for_update().get(pk=batch.pk)
        if locked.method != PaymentMethod.EFT or locked.status != PaymentBatchStatus.GENERATED:
            raise _refuse(
                _("Only an EFT batch with its file ready can be marked as sent."),
                "purchases.batch.not_generated",
            )
        locked.status = PaymentBatchStatus.SENT
        locked.sent_at = timezone.now()
        locked.sent_by = person
        locked.save()
        audit.record(
            "purchases.payment_batch.sent",
            obj=locked,
            changes={"status": [PaymentBatchStatus.GENERATED, PaymentBatchStatus.SENT]},
            meta={"file": locked.file_name, "sha256": locked.file_sha256},
            actor=person,
        )
        return locked


def cancel(batch: PaymentBatch, user: Any = None, *, reason: str) -> PaymentBatch:
    """Cancel a batch, voiding its payments and cheques (module docstring)."""
    person = _person(user)
    why = " ".join((reason or "").split())
    if not why:
        raise _refuse(_("Say why the batch is cancelled."), "purchases.batch.reason_required")
    with org_context(batch.organisation), transaction.atomic():
        locked = PaymentBatch._base_manager.select_for_update().get(pk=batch.pk)
        if locked.status in (PaymentBatchStatus.CONFIRMED, PaymentBatchStatus.CANCELLED):
            raise _refuse(
                _("A confirmed or cancelled batch can't be cancelled."),
                "purchases.batch.not_cancellable",
            )
        for cheque in locked.cheques.exclude(status=ChequeStatus.VOID).order_by("number"):
            if cheque.status == ChequeStatus.CLEARED:
                raise _refuse(
                    _("Cheque %(number)s has cleared: the batch can't be cancelled."),
                    "purchases.batch.cheque_cleared",
                    number=str(cheque),
                )
            cheques.void_cheque(cheque, person, reason=why)
        for payment in locked.payments.exclude(status=BillPaymentStatus.VOID).order_by("pk"):
            bill_payments.void_payment(payment, person, reason=why)
        locked.refresh_from_db()
        previous = locked.status
        locked.status = PaymentBatchStatus.CANCELLED
        locked.cancelled_at = timezone.now()
        locked.cancel_reason = why[:500]
        locked.save()
        audit.record(
            "purchases.payment_batch.cancelled",
            obj=locked,
            changes={"status": [previous, PaymentBatchStatus.CANCELLED]},
            meta={"reason": why},
            actor=person,
        )
        return locked


__all__ = [
    "PaymentRefused",
    "build",
    "cancel",
    "candidates",
    "issue_cheques",
    "mark_sent",
    "post_bank_batch",
]
