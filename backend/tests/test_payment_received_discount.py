"""E-07-T05 — customer payment integration (D-05): a payment inside the invoice's 2/10 window
posts the early-payment discount (Dr bank 1,107.40 / Dr Sales discounts given 22.60 / Cr AR
1,130.00) and the invoice is Paid; auto-allocation knows the discounted balance so the rest goes
to the next invoice; outside the window no discount; the tax-adjust option debits the HST share
to GST/HST payable; a discounted allocation is undone only by voiding the payment."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum

from numo9.banking.services import create_bank_account
from numo9.contacts.models import PaymentTerm
from numo9.ledger.models import JournalLine
from numo9.sales.models import Invoice, InvoiceStatus, PaymentAllocation
from numo9.sales.payment_changes import PaymentChangeRefused, delete_payment, unallocate_payment
from numo9.sales.posting import approve
from numo9.sales.receipts import receive_payment
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import DAY, draft, sales_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books()
    books.update(people(books["org"]))
    books["bank"] = create_bank_account(books["org"], type="chequing", display_name="TD Chequing")
    books["customer"] = books["customers"]["ON"]
    with org_context(books["org"]):
        books["term"] = PaymentTerm.objects.get(code="2_10_net_30")
    return books


def invoice(books: dict[str, Any], price: str = "1000.00", date: dt.date = DAY) -> Invoice:
    """``price`` + 13 % HST on 2/10 net 30."""
    made: Invoice = approve(
        draft(books, [("1", price, "sales.ON.standard")], date=date, terms=books["term"]),
        books["owner"],
    )
    return made


def balance(books: dict[str, Any], role: str) -> Decimal:
    with org_context(books["org"]):
        sums = JournalLine.objects.filter(account__system_role=role).aggregate(
            d=Sum("debit"), c=Sum("credit")
        )
        return (sums["d"] or D(0)) - (sums["c"] or D(0))


def status(row: Invoice) -> str:
    with org_context(row.organisation):
        return str(Invoice.objects.get(pk=row.pk).status)


def test_early_payment_posts_the_discount(books: dict[str, Any]) -> None:
    owed = invoice(books)  # 1,130.00 — 2 % = 22.60
    payment = receive_payment(
        books["customer"],
        books["bank"],
        DAY + dt.timedelta(days=10),
        D("1107.40"),
        books["owner"],
        allocations=[(owed, D("1107.40"))],
    )
    with org_context(books["org"]):
        (allocation,) = PaymentAllocation.objects.filter(payment=payment)
    assert (allocation.amount, allocation.discount) == (D("1107.40"), D("22.60"))
    assert balance(books, "sales_discounts") == D("22.60")
    assert balance(books, "ar") == D("0.00")
    assert balance(books, "gst_hst_payable") == D("-130.00")  # no tax adjustment by default
    assert status(owed) == InvoiceStatus.PAID


def test_auto_allocation_uses_the_discounted_balance(books: dict[str, Any]) -> None:
    first = invoice(books)
    second = invoice(books, "100.00", DAY + dt.timedelta(days=1))  # 113.00, 2.26 off
    payment = receive_payment(
        books["customer"], books["bank"], DAY + dt.timedelta(days=5), D("1218.14"), books["owner"]
    )
    with org_context(books["org"]):
        rows = list(PaymentAllocation.objects.filter(payment=payment).order_by("pk"))
    assert [(r.invoice_id, r.amount, r.discount) for r in rows] == [
        (first.pk, D("1107.40"), D("22.60")),
        (second.pk, D("110.74"), D("2.26")),
    ]
    assert {status(first), status(second)} == {InvoiceStatus.PAID}
    assert balance(books, "ar") == D("0.00")


def test_late_payment_takes_no_discount(books: dict[str, Any]) -> None:
    owed = invoice(books)
    receive_payment(
        books["customer"],
        books["bank"],
        DAY + dt.timedelta(days=11),
        D("1107.40"),
        books["owner"],
        allocations=[(owed, D("1107.40"))],
    )
    assert balance(books, "sales_discounts") == D("0.00")
    assert status(owed) == InvoiceStatus.PARTIALLY_PAID


def test_tax_adjust_debits_the_tax_share(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        books["term"].discount_tax_adjust = True
        books["term"].save()
    owed = invoice(books)
    receive_payment(
        books["customer"],
        books["bank"],
        DAY,
        D("1107.40"),
        books["owner"],
        allocations=[(owed, D("1107.40"))],
    )
    # 22.60 × 130 / 1130 = 2.60 of HST; 20.00 to Sales discounts given.
    assert balance(books, "gst_hst_payable") == D("-127.40")
    assert balance(books, "sales_discounts") == D("20.00")
    assert balance(books, "ar") == D("0.00")


def test_discounted_allocation_is_undone_by_voiding_the_payment(books: dict[str, Any]) -> None:
    owed = invoice(books)
    payment = receive_payment(
        books["customer"],
        books["bank"],
        DAY,
        D("1107.40"),
        books["owner"],
        allocations=[(owed, D("1107.40"))],
    )
    with org_context(books["org"]):
        allocation = PaymentAllocation.objects.get(payment=payment)
    with pytest.raises(PaymentChangeRefused) as refused:
        unallocate_payment(allocation, books["owner"])
    assert refused.value.code == "sales.allocation.discounted"
    delete_payment(payment, books["owner"], reason="Entered twice")
    assert balance(books, "sales_discounts") == D("0.00")
    assert balance(books, "ar") == D("1130.00")
    assert status(owed) != InvoiceStatus.PAID
