"""Changing a customer payment after it was recorded (D-05-T05): unallocate, reallocate, delete.

The service API (the D-05-T08 endpoints call these; every refusal is a ``PaymentChangeRefused``
— a ``LedgerError`` — with a stable ``code`` and ``http_status``):

``unallocate_payment(allocation, user, reason="") -> PaymentAllocation``
    Remove one allocation of a payment or a customer credit (``allocations.unallocate``: the row
    is kept with ``reversed_at``, the invoice owes the amount again and its status is refreshed).
    Audit event ``sales.allocation.removed`` with the invoice, the amount and the reason.
    The freed amount stays **on the payment as unallocated** (the customer's credit balance on
    accounts receivable is unchanged) — or back on the credit — ready to be reallocated.
    Removing an allocation already removed is refused (``sales.allocation.already_removed``, 409).

``reallocate_payment(allocation, plan, user, reason="") -> list[PaymentAllocation]``
    In **one transaction**: remove ``allocation`` and apply ``plan`` (``[(invoice, amount)]``)
    from the same payment or credit — the D-05-T02 rules apply (each ≤ the invoice's open balance,
    the same customer, the total ≤ what the source then has left: ``sales.allocation.*``); a
    refusal leaves the original allocation in place. Audit event ``sales.allocation.reallocated``
    with ``from`` (the removed allocation) and ``to`` (the new ones).

``delete_payment(payment, user, reason) -> CustomerPayment``
    A posted payment is never removed: deleting **voids** it. Refused when

    - the payment is **reconciled** — its bank line is in an active reconciliation match (F-05):
      409 ``sales.payment.reconciled``; the message names the reconciliation (bank account,
      statement line date, amount and description) and ``params`` carry ``reconciliation`` (the
      match's public id), ``bank_account`` and ``statement_lines`` — unreconcile it first;
    - the overpayment / prepayment credit it left was applied or refunded: 409
      ``sales.payment.credit_used`` (remove those first);
    - already void: 409 ``sales.payment.void``; no reason: 400 ``sales.payment.reason_required``.

    Otherwise, in one transaction: every active allocation is removed (as above), the unused
    credit is withdrawn (soft-deleted), the journal is reversed on the payment's date (the AR and
    general-ledger lock dates apply: 409 ``lock.violation``) and the status becomes Void. Audit
    event ``sales.payment.deleted`` with the reason.

What a payment can still allocate is its amount less its active allocations **and** less the
credit it left (``allocations.available``), so freed money is never counted twice.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.audit.service import record as audit
from numo9.ledger.models import LedgerError
from numo9.ledger.renumber import acting_as
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from .allocations import CENT, allocate, unallocate
from .models import (
    CustomerCredit,
    CustomerPayment,
    Invoice,
    PaymentAllocation,
    PaymentStatus,
)


class PaymentChangeRefused(LedgerError):
    """A change of a payment the rules refuse; ``http_status`` is the API's answer."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        http_status: int = 409,
        params: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, params=params)
        self.http_status = http_status
        self.data: dict[str, Any] = dict(params or {})


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _allocation_meta(row: PaymentAllocation) -> dict[str, Any]:
    return {
        "allocation": str(row.pk),
        "invoice": str(row.invoice.public_id),
        "invoice_number": row.invoice.number,
        "amount": f"{Decimal(row.amount):.2f}",
        "discount": f"{Decimal(row.discount):.2f}",
        "payment": str(row.payment.public_id) if row.payment else "",
        "credit": str(row.credit.public_id) if row.credit else "",
    }


def _remove(
    allocation: PaymentAllocation, person: Any, reason: str, *, voiding: Any = None
) -> PaymentAllocation:
    row = PaymentAllocation._base_manager.select_for_update().get(pk=allocation.pk)
    if row.reversed_at is not None:
        raise PaymentChangeRefused(
            _("This allocation was already removed."), code="sales.allocation.already_removed"
        )
    removed = unallocate(row, person, voiding=voiding)
    removed = PaymentAllocation._base_manager.select_related("invoice", "payment", "credit").get(
        pk=removed.pk
    )
    audit(
        "sales.allocation.removed",
        obj=removed.invoice,
        meta={**_allocation_meta(removed), "reason": reason},
        actor=person,
    )
    return removed


def _refuse_discounted(allocation: PaymentAllocation) -> None:
    """An allocation that took an early-payment discount (E-07-T05) is undone with its payment:
    the discount was posted with the payment (Dr Sales discounts given), so only voiding the
    payment reverses both."""
    if Decimal(allocation.discount or 0) > 0:
        raise PaymentChangeRefused(
            _(
                "This allocation took an early-payment discount: delete (void) the payment to "
                "undo it, then record it again."
            ),
            code="sales.allocation.discounted",
        )


def unallocate_payment(
    allocation: PaymentAllocation, user: Any = None, *, reason: str = ""
) -> PaymentAllocation:
    """Remove one allocation (module docstring)."""
    person = _person(user)
    _refuse_discounted(allocation)
    with org_context(allocation.organisation), transaction.atomic(), acting_as(person):
        return _remove(allocation, person, " ".join((reason or "").split()))


def reallocate_payment(
    allocation: PaymentAllocation,
    plan: Iterable[tuple[Invoice, Decimal]],
    user: Any = None,
    *,
    reason: str = "",
) -> list[PaymentAllocation]:
    """Move an allocation to other invoices (module docstring)."""
    person = _person(user)
    text = " ".join((reason or "").split())
    _refuse_discounted(allocation)
    with org_context(allocation.organisation), transaction.atomic(), acting_as(person):
        removed = _remove(allocation, person, text)
        source: CustomerPayment | CustomerCredit = removed.payment or removed.credit  # type: ignore[assignment]
        made = allocate(source, list(plan), person)
        audit(
            "sales.allocation.reallocated",
            obj=source,
            meta={
                "from": _allocation_meta(removed),
                "to": [
                    {"invoice": str(a.invoice.public_id), "amount": f"{a.amount:.2f}"} for a in made
                ],
                "reason": text,
            },
            actor=person,
        )
        return made


def reconciliation_of(payment: CustomerPayment) -> Any:
    """The active reconciliation match holding the payment's bank line, or None (F-05)."""
    if payment.journal_entry_id is None:
        return None
    from numo9.banking.models import ReconciliationMatch

    return (
        ReconciliationMatch.objects.filter(
            ledger_items__entry_id=payment.journal_entry_id, ledger_items__active=True
        )
        .select_related("bank_account")
        .first()
    )


def _refuse_reconciled(payment: CustomerPayment) -> None:
    found = reconciliation_of(payment)
    if found is None:
        return
    from numo9.banking.models import StatementLine

    lines = list(
        StatementLine._base_manager.filter(
            reconciliation_items__match=found, reconciliation_items__active=True
        ).order_by("date", "pk")
    )
    first = lines[0] if lines else None
    raise PaymentChangeRefused(
        _(
            "This payment is reconciled with the %(account)s statement line of %(date)s "
            "(%(amount)s, %(description)s) — reconciliation %(reconciliation)s. Unreconcile it "
            "first, then delete the payment."
        ),
        code="sales.payment.reconciled",
        params={
            "reconciliation": str(found.public_id),
            "bank_account": found.bank_account.display_name,
            "account": found.bank_account.display_name,
            "date": first.date.isoformat() if first else "",
            "amount": f"{Decimal(first.amount):.2f}" if first else "",
            "description": (first.description or first.payee) if first else "",
            "statement_lines": [str(line.public_id) for line in lines],
        },
    )


def delete_payment(payment: CustomerPayment, user: Any = None, *, reason: str) -> CustomerPayment:
    """Void a payment (module docstring)."""
    from django.utils import timezone

    from numo9.ledger.services import reverse

    text = " ".join((reason or "").split())
    if not text:
        raise PaymentChangeRefused(
            _("Say why the payment is deleted."),
            code="sales.payment.reason_required",
            http_status=400,
        )
    person = _person(user)
    with org_context(payment.organisation), transaction.atomic(), acting_as(person):
        locked = CustomerPayment._base_manager.select_for_update().get(pk=payment.pk)
        if locked.status == PaymentStatus.VOID:
            raise PaymentChangeRefused(
                _("This payment is already void."), code="sales.payment.void"
            )
        _refuse_reconciled(locked)
        credits = list(
            CustomerCredit._base_manager.select_for_update().filter(
                payment=locked, deleted_at__isnull=True
            )
        )
        for credit in credits:
            if credit.applied > 0 or Decimal(credit.amount_refunded) > 0:
                raise PaymentChangeRefused(
                    _(
                        "The credit this payment left was used (applied to an invoice or "
                        "refunded): remove that first."
                    ),
                    code="sales.payment.credit_used",
                    params={"credit": str(credit.public_id)},
                )
        for row in locked.allocations.filter(reversed_at__isnull=True).order_by("pk"):
            _remove(row, person, text, voiding=locked.journal_entry)
        for credit in credits:
            credit.deleted_at = timezone.now()
            credit.save(update_fields=["deleted_at", "updated_at"])
        if locked.journal_entry is not None:
            reverse(
                locked.journal_entry,
                date=locked.date,
                narration=_("Deleted payment: %(reason)s") % {"reason": text},
                user=person,
                module=LockModule.AR,
            )
        locked.status = PaymentStatus.VOID
        locked.save(update_fields=["status"])
        audit(
            "sales.payment.deleted",
            obj=locked,
            meta={"reason": text, "amount": f"{Decimal(locked.amount).quantize(CENT):.2f}"},
            actor=person,
        )
        payment.refresh_from_db()
        return locked
