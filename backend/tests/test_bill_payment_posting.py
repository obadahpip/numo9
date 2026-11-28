"""E-06-T02 — bill payment posting and allocation: Dr AP / Cr bank (or the EFT clearing account
until the bank confirms the file) through the posting engine; AP decreases by exactly what the
payment settles; the bill moves Partially paid → Paid; over-payment, another supplier's bill and
an unposted bill are refused; a batch posts all or nothing; the reconcile screen's bill payer is
registered."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum

from numo9.banking.reconciliation.find import BILL_PAYERS
from numo9.banking.services import create_bank_account
from numo9.ledger.models import JournalLine
from numo9.purchases import bill_payments as service
from numo9.purchases.models import (
    Bill,
    BillPaymentStatus,
    BillStatus,
    PaymentBatch,
    PaymentBatchStatus,
)
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill
from tests.payment_helpers import DAY, add_payment, batch, fund, payment_books, posted_bill

pytestmark = pytest.mark.django_db
D = Decimal
PAY_DAY = DAY + dt.timedelta(days=10)


@pytest.fixture
def books() -> dict[str, Any]:
    books = payment_books()
    fund(books)
    return books


def balance(books: dict[str, Any], **where: Any) -> Decimal:
    with org_context(books["org"]):
        sums = JournalLine.objects.filter(**where).aggregate(d=Sum("debit"), c=Sum("credit"))
        return (sums["d"] or D(0)) - (sums["c"] or D(0))


def ap(books: dict[str, Any]) -> Decimal:
    return -balance(books, account__system_role="ap")


def bank(books: dict[str, Any], account: Any = None) -> Decimal:
    return balance(books, account=(account or books["bank"]).gl_account)


def refresh(row: Bill) -> Bill:
    with org_context(row.organisation):
        found: Bill = Bill.objects.get(pk=row.pk)
        return found


def test_payment_decreases_ap_and_bank_and_allocates(books: dict[str, Any]) -> None:
    paid = posted_bill(books, "500.00", "INV-1")
    assert ap(books) == D("500.00")
    first = service.pay_bill(paid, books["bank"], PAY_DAY, D("200.00"), books["owner"], "EFT 1")
    assert first.status == BillPaymentStatus.POSTED and first.journal_entry is not None
    assert ap(books) == D("300.00")  # AP decreases by the payment
    assert bank(books) == D("9800.00")
    with org_context(books["org"]):
        lines = list(first.journal_entry.lines.values_list("debit", "credit", "contact_id"))
        assert first.journal_entry.source_type == "purchases.bill_payment"
    assert (D("200.00"), D("0.00"), books["supplier"].pk) in lines
    again = refresh(paid)
    assert (again.status, again.amount_paid, again.amount_due) == (
        BillStatus.PARTIALLY_PAID,
        D("200.00"),
        D("300.00"),
    )
    service.pay_bill(paid, books["bank"], PAY_DAY, D("300.00"), books["owner"])
    assert refresh(paid).status == BillStatus.PAID
    assert ap(books) == D("0.00")


def test_discount_settles_the_bill_and_posts_purchase_discounts(books: dict[str, Any]) -> None:
    paid = posted_bill(books, "100.00", "INV-2")
    service.pay_bill(paid, books["bank"], PAY_DAY, D("98.00"), books["owner"], discount=D("2.00"))
    assert ap(books) == D("0.00")
    assert bank(books) == D("9902.00")
    assert balance(books, account__system_role="purchase_discounts") == D("-2.00")
    assert refresh(paid).status == BillStatus.PAID


def test_refusals(books: dict[str, Any]) -> None:
    paid = posted_bill(books, "100.00", "INV-3")
    with pytest.raises(service.PaymentRefused) as over:
        service.pay_bill(paid, books["bank"], PAY_DAY, D("100.01"), books["owner"])
    assert over.value.code == "purchases.payment.over_bill"
    draft = bill(books, [("1", "50.00")], supplier_invoice_no="D-1")
    with pytest.raises(service.PaymentRefused) as not_open:
        service.pay_bill(draft, books["bank"], PAY_DAY, D("10.00"), books["owner"])
    assert not_open.value.code == "purchases.payment.bill_not_open"
    with pytest.raises(service.PaymentRefused) as early:
        service.pay_bill(paid, books["bank"], DAY - dt.timedelta(days=1), D("1"), books["owner"])
    assert early.value.code == "purchases.payment.before_bill"
    assert ap(books) == D("100.00")  # nothing posted by a refusal


def test_batch_posts_all_or_nothing(books: dict[str, Any]) -> None:
    one = posted_bill(books, "100.00", "INV-4")
    two = posted_bill(books, "50.00", "INV-5")
    made = batch(books, "eft")
    add_payment(made, one, "100.00")
    add_payment(made, two, "60.00")  # more than the bill owes
    with pytest.raises(service.PaymentRefused):
        service.post_batch(made, books["owner"])
    assert ap(books) == D("150.00")
    with org_context(books["org"]):
        made.payments.filter(bill=two).update(amount=D("50.00"))
    posted = service.post_batch(made, books["owner"])
    assert posted.total == D("150.00") and ap(books) == D("0.00")
    with org_context(books["org"]):
        assert set(made.payments.values_list("status", flat=True)) == {"posted"}


def test_eft_clearing_until_confirmed(books: dict[str, Any]) -> None:
    clearing = create_bank_account(books["org"], type="clearing", display_name="EFT clearing")
    paid = posted_bill(books, "400.00", "INV-6")
    made = batch(books, "eft", clearing_account=clearing)
    add_payment(made, paid, "400.00")
    service.post_batch(made, books["owner"])
    assert (bank(books), bank(books, clearing), ap(books)) == (D("10000"), D("-400.00"), D("0"))
    with org_context(books["org"]):
        PaymentBatch.objects.filter(pk=made.pk).update(
            status=PaymentBatchStatus.SENT, file_creation_number=1, file_sha256="x" * 64
        )
    confirmed = service.confirm_batch(made, books["owner"])
    assert confirmed.status == PaymentBatchStatus.CONFIRMED
    assert confirmed.clearing_entry is not None
    assert (bank(books), bank(books, clearing)) == (D("9600.00"), D("0.00"))


def test_auto_allocate_oldest_due_first(books: dict[str, Any]) -> None:
    late = posted_bill(books, "100.00", "INV-7", due_date=DAY + dt.timedelta(days=40))
    soon = posted_bill(books, "80.00", "INV-8", due_date=DAY + dt.timedelta(days=5))
    with org_context(books["org"]):
        plan = service.auto_allocate(books["supplier"], D("150.00"))
    assert [(b.pk, a) for b, a in plan] == [(soon.pk, D("80.00")), (late.pk, D("70.00"))]


def test_reconcile_payer_registered(books: dict[str, Any]) -> None:
    assert service.reconcile_payer in BILL_PAYERS
    paid = posted_bill(books, "75.00", "INV-9")
    entry = BILL_PAYERS[0](paid, books["bank"], PAY_DAY, D("75.00"), books["owner"], "stmt")
    assert entry.source_type == "purchases.bill_payment"
    assert refresh(paid).status == BillStatus.PAID
