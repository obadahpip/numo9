"""E-06-T08 — void cheque (reverse payment) and reprint: voiding a cheque reverses its posted
payments (AP and the bank back to before, the bill owing again, the batch total down), needs a
reason and is audited; a cleared cheque can't be voided; a misfed cheque is reprinted under the
next number with its payments, the old one voided."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum

from numo9.audit.models import AuditEvent
from numo9.ledger.models import JournalLine
from numo9.purchases import bill_payments, cheques
from numo9.purchases.models import (
    Bill,
    BillPayment,
    BillPaymentStatus,
    BillStatus,
    Cheque,
    ChequeStatus,
    PaymentBatch,
)
from numo9.tenancy.context import org_context
from tests.payment_helpers import add_payment, batch, fund, payment_books, posted_bill

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = payment_books()
    fund(books)
    return books


def balance(books: dict[str, Any], **where: Any) -> Decimal:
    with org_context(books["org"]):
        sums = JournalLine.objects.filter(**where).aggregate(d=Sum("debit"), c=Sum("credit"))
        return (sums["d"] or D(0)) - (sums["c"] or D(0))


def paid_by_cheque(books: dict[str, Any], *amounts: str) -> tuple[PaymentBatch, Cheque]:
    made = batch(books, "cheque")
    rows = [
        add_payment(made, posted_bill(books, amount, f"C{made.pk}-{n}"), amount)
        for n, amount in enumerate(amounts)
    ]
    bill_payments.post_batch(made, books["owner"])
    total = sum((D(a) for a in amounts), D(0))
    with org_context(books["org"]):
        rows = list(BillPayment.objects.filter(pk__in=[r.pk for r in rows]))
    cheque = cheques.issue(
        books["bank"], books["supplier"], total, made.payment_date, payments=rows, batch=made
    )
    return made, cheque


def test_void_cheque_reverses_its_payments(books: dict[str, Any]) -> None:
    made, cheque = paid_by_cheque(books, "300.00", "200.00")
    assert -balance(books, account__system_role="ap") == D("0.00")
    assert balance(books, account=books["bank"].gl_account) == D("9500.00")
    with pytest.raises(cheques.ChequeRefused) as no_reason:
        cheques.void_cheque(cheque, books["owner"], reason="  ")
    assert no_reason.value.code == "purchases.cheque.reason_required"
    voided = cheques.void_cheque(cheque, books["owner"], reason="Lost in the mail")
    assert voided.status == ChequeStatus.VOID and voided.void_reason == "Lost in the mail"
    assert -balance(books, account__system_role="ap") == D("500.00")  # owed again
    assert balance(books, account=books["bank"].gl_account) == D("10000.00")
    with org_context(books["org"]):
        rows = list(BillPayment.objects.filter(batch=made))
        assert {r.status for r in rows} == {BillPaymentStatus.VOID}
        assert all(r.void_entry is not None and r.cheque_id == cheque.pk for r in rows)
        assert {b.status for b in Bill.objects.filter(payments__batch=made)} == {
            BillStatus.AWAITING_PAYMENT
        }
        assert PaymentBatch.objects.get(pk=made.pk).total == D("0.00")
        assert AuditEvent.objects.filter(action="purchases.bill_payment.voided").count() == 2
        assert AuditEvent.objects.filter(action="purchases.cheque.void").exists()


def test_cleared_cheque_cannot_be_voided(books: dict[str, Any]) -> None:
    _made, cheque = paid_by_cheque(books, "100.00")
    cheques.change_status(cheque, ChequeStatus.PRINTED)
    cheques.change_status(cheque, ChequeStatus.CLEARED)
    with pytest.raises(cheques.ChequeRefused) as refused:
        cheques.void_cheque(cheque, books["owner"], reason="Too late")
    assert refused.value.code == "purchases.cheque.bad_move"
    assert -balance(books, account__system_role="ap") == D("0.00")  # still paid


def test_reprint_after_misfeed(books: dict[str, Any]) -> None:
    _made, cheque = paid_by_cheque(books, "250.00")
    cheques.change_status(cheque, ChequeStatus.PRINTED)
    new = cheques.reprint(cheque, books["owner"], reason="Printer jam")
    assert new.number == cheque.number + 1 and new.reissue_of_id == cheque.pk
    assert (new.amount, new.payee_id, new.status) == (D("250.00"), cheque.payee_id, "issued")
    with org_context(books["org"]):
        old = Cheque.objects.get(pk=cheque.pk)
        payment = BillPayment.objects.get(cheque=new)
    assert old.status == ChequeStatus.VOID
    assert old.void_reason == f"Printer jam — Reprinted as {new}"
    assert payment.status == BillPaymentStatus.POSTED and payment.reference == str(new)
    assert -balance(books, account__system_role="ap") == D("0.00")  # the payment stands
    with pytest.raises(cheques.ChequeRefused):
        cheques.reprint(old, books["owner"])


def test_void_pending_payment(books: dict[str, Any]) -> None:
    made = batch(books, "cheque")
    row = add_payment(made, posted_bill(books, "80.00", "P-1"), "80.00")
    voided = bill_payments.void_payment(row, books["owner"], reason="Not this week")
    assert voided.status == BillPaymentStatus.VOID and voided.void_entry is None
    with pytest.raises(bill_payments.PaymentRefused):
        bill_payments.void_payment(row, books["owner"], reason="again")
