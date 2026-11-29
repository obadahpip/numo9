"""E-07-T04 — bill payment integration: a payment inside the 2/10 window posts the early-payment
discount automatically (Dr AP 113.00 / Cr bank 110.74 / Cr Purchase discounts received 2.26) and
the bill is Paid; outside the window no discount; a part payment earns its pro-rata share; the
tax-adjust option of the term moves the HST share of the discount to the ITC account; a batch's
payments take the discount at the batch's payment date."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum

from numo9.contacts.models import PaymentTerm
from numo9.ledger.models import JournalLine
from numo9.purchases import batches, bill_payments
from numo9.purchases.bill_posting import approve
from numo9.purchases.models import Bill, BillStatus, DiscountSource
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill
from tests.payment_helpers import DAY, fund, payment_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = payment_books()
    fund(books)
    with org_context(books["org"]):
        books["term"] = PaymentTerm.objects.get(code="2_10_net_30")
    return books


def taxed_bill(books: dict[str, Any], number: str, price: str = "100.00") -> Bill:
    """A bill of ``price`` + 13 % HST on 2/10 net 30, dated ``DAY``."""
    return approve(
        bill(
            books,
            [("1", price)],
            tax="purchase.ON.standard",
            supplier_invoice_no=number,
            terms=books["term"],
        ),
        books["owner"],
    )


def balance(books: dict[str, Any], role: str) -> Decimal:
    with org_context(books["org"]):
        rows = JournalLine.objects.filter(account__system_role=role)
        sums = rows.aggregate(d=Sum("debit"), c=Sum("credit"))
        return (sums["d"] or D(0)) - (sums["c"] or D(0))


def status(row: Bill) -> str:
    with org_context(row.organisation):
        return str(Bill.objects.get(pk=row.pk).status)


def test_payment_inside_the_window_posts_the_discount(books: dict[str, Any]) -> None:
    paid = taxed_bill(books, "D-1")  # 113.00, discount 2 % of the total = 2.26
    last_day = DAY + dt.timedelta(days=10)
    payment = bill_payments.pay_bill(paid, books["bank"], last_day, D("110.74"), books["owner"])
    assert (payment.discount, payment.discount_source) == (D("2.26"), DiscountSource.AUTO)
    assert balance(books, "purchase_discounts") == D("-2.26")
    assert balance(books, "ap") == D("0.00")
    assert status(paid) == BillStatus.PAID
    assert balance(books, "itc_receivable") == D("13.00")  # no tax adjustment by default


def test_payment_outside_the_window_takes_no_discount(books: dict[str, Any]) -> None:
    paid = taxed_bill(books, "D-2")
    day_after = DAY + dt.timedelta(days=11)
    payment = bill_payments.pay_bill(paid, books["bank"], day_after, D("110.74"), books["owner"])
    assert payment.discount == D("0.00")
    assert balance(books, "purchase_discounts") == D("0.00")
    assert status(paid) == BillStatus.PARTIALLY_PAID  # 2.26 still owed
    with pytest.raises(bill_payments.PaymentRefused):  # inside the window it's over-paid
        bill_payments.pay_bill(paid, books["bank"], day_after, D("2.27"), books["owner"])


def test_part_payment_earns_its_share(books: dict[str, Any]) -> None:
    paid = taxed_bill(books, "D-3", "1000.00")  # 1130.00, full discount 22.60
    first = bill_payments.pay_bill(paid, books["bank"], DAY, D("553.70"), books["owner"])
    # 22.60 × 553.70 / (1130.00 − 22.60) = 11.30
    assert first.discount == D("11.30")
    second = bill_payments.pay_bill(paid, books["bank"], DAY, D("553.70"), books["owner"])
    assert second.discount == D("11.30")  # the discounts add up to 22.60
    assert status(paid) == BillStatus.PAID


def test_tax_adjust_option_moves_the_tax_share_to_the_itc(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        term = books["term"]
        term.discount_tax_adjust = True
        term.save()
    paid = taxed_bill(books, "D-4")
    bill_payments.pay_bill(paid, books["bank"], DAY, D("110.74"), books["owner"])
    # 2.26 × 13 / 113 = 0.26 of HST; 2.00 to Purchase discounts received.
    assert balance(books, "itc_receivable") == D("12.74")
    assert balance(books, "purchase_discounts") == D("-2.00")
    assert balance(books, "ap") == D("0.00")


def test_batch_payment_takes_the_discount_at_the_payment_date(books: dict[str, Any]) -> None:
    paid = taxed_bill(books, "D-5")
    made = batches.build(
        books["bank"], "bank", DAY + dt.timedelta(days=5), [(paid, D("110.74"), None)]
    )
    done = batches.post_bank_batch(made, books["owner"])
    assert done.status == "confirmed" and done.total == D("110.74")
    with org_context(books["org"]):
        assert made.payments.get().discount == D("2.26")
    assert status(paid) == BillStatus.PAID
