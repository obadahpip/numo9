"""D-05-T03 — posting a payment received: Dr bank / Cr accounts receivable (one line per invoice
allocated) / Cr accounts receivable for the customer credit (what is left); AR for the customer
decreases by **exactly the payment**; the bank lock date and the AR lock date both refuse it,
leaving nothing written."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.banking.services import create_bank_account
from numo9.ledger.models import JournalEntry, JournalLine
from numo9.orgsettings.locks import LockedPeriod
from numo9.orgsettings.models import LockDate
from numo9.sales.allocations import AllocationRefused
from numo9.sales.models import CustomerCredit, CustomerPayment, PaymentAllocation
from numo9.sales.posting import approve
from numo9.sales.receipts import receive_payment, refund_credit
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
    return books


def invoice(books: dict[str, Any], price: str = "1000.00") -> Any:
    return approve(draft(books, [("1", price, "sales.ON.standard")]), books["owner"])


def ar_balance(books: dict[str, Any]) -> Decimal:
    with org_context(books["org"]):
        net = JournalLine.objects.filter(
            account__system_role="ar", contact=books["customer"]
        ).aggregate(net=Sum("debit") - Sum("credit"))["net"]
    return D(net or 0)


def lines_of(
    entry: JournalEntry | None, books: dict[str, Any]
) -> list[tuple[str, Decimal, Decimal, str]]:
    assert entry is not None
    bank = books["bank"].gl_account.code
    with org_context(books["org"]):
        return [
            (
                "bank" if line.account.code == bank else line.account.system_role,
                line.debit,
                line.credit,
                line.description,
            )
            for line in entry.lines.select_related("account").order_by("pk")
        ]


def test_partial_payment_posts_dr_bank_cr_ar(books: dict[str, Any]) -> None:
    owed = invoice(books)  # 1,130.00
    assert ar_balance(books) == D("1130.00")
    paid = receive_payment(books["customer"], books["bank"], DAY, D("500.00"), books["owner"])
    assert lines_of(paid.journal_entry, books) == [
        ("bank", D("500.00"), D("0.00"), ""),
        ("ar", D("0.00"), D("500.00"), f"Invoice {owed.number}"),
    ]
    entry = paid.journal_entry
    assert entry is not None and (entry.date, entry.source_type) == (DAY, "sales.payment")
    assert ar_balance(books) == D("630.00")  # exactly −500.00


def test_two_invoices_and_an_overpayment_post_the_credit_leg(books: dict[str, Any]) -> None:
    first, second = invoice(books, "100.00"), invoice(books, "100.00")  # 113.00 each
    paid = receive_payment(books["customer"], books["bank"], DAY, D("300.00"), books["owner"])
    assert lines_of(paid.journal_entry, books) == [
        ("bank", D("300.00"), D("0.00"), ""),
        ("ar", D("0.00"), D("113.00"), f"Invoice {first.number}"),
        ("ar", D("0.00"), D("113.00"), f"Invoice {second.number}"),
        ("ar", D("0.00"), D("74.00"), "Customer credit"),
    ]
    with org_context(books["org"]):
        assert CustomerCredit.objects.get().amount == D("74.00")
    assert ar_balance(books) == D("-74.00")  # 226.00 − 300.00


def test_a_prepayment_is_all_customer_credit(books: dict[str, Any]) -> None:
    paid = receive_payment(books["customer"], books["bank"], DAY, D("250.00"), books["owner"])
    assert lines_of(paid.journal_entry, books) == [
        ("bank", D("250.00"), D("0.00"), ""),
        ("ar", D("0.00"), D("250.00"), "Customer credit"),
    ]


def nothing_written(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        assert not CustomerPayment.objects.exists()
        assert not PaymentAllocation.objects.exists()
        assert not CustomerCredit.objects.exists()
        assert not JournalEntry.objects.filter(source_type="sales.payment").exists()


@pytest.mark.parametrize("module", ["bank", "ar"])
def test_bank_and_ar_lock_dates_refuse(books: dict[str, Any], module: str) -> None:
    invoice(books)
    with org_context(books["org"]):
        LockDate(organisation=books["org"], module=module, level="everyone", date=DAY).save()
    with pytest.raises(LockedPeriod) as refused:
        receive_payment(books["customer"], books["bank"], DAY, D("100.00"), books["owner"])
    assert refused.value.violation.module == module
    nothing_written(books)
    # the day after the lock posts
    receive_payment(
        books["customer"], books["bank"], DAY + dt.timedelta(days=1), D("100.00"), books["owner"]
    )
    assert ar_balance(books) == D("1030.00")


def test_a_plan_over_the_payment_is_refused_unposted(books: dict[str, Any]) -> None:
    owed = invoice(books)
    with pytest.raises(AllocationRefused) as over:
        receive_payment(
            books["customer"],
            books["bank"],
            DAY,
            D("100.00"),
            books["owner"],
            allocations=[(owed, D("100.01"))],
        )
    assert over.value.code == "sales.allocation.over_source"
    nothing_written(books)


def test_a_refund_on_a_bank_locked_date_is_refused(books: dict[str, Any]) -> None:
    receive_payment(books["customer"], books["bank"], DAY, D("50.00"), books["owner"])
    with org_context(books["org"]):
        credit = CustomerCredit.objects.get()
        LockDate(organisation=books["org"], module="bank", level="everyone", date=DAY).save()
    with pytest.raises(LockedPeriod):
        refund_credit(credit, books["bank"], DAY, D("10.00"), books["owner"])
    with org_context(books["org"]):
        credit.refresh_from_db()
        assert credit.remaining == D("50.00") and not credit.refunds.exists()


@settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(
    prices=st.lists(st.integers(1, 200_000), min_size=0, max_size=3),
    cents=st.integers(1, 500_000),
)
def test_ar_decreases_by_exactly_the_payment(
    books: dict[str, Any], prices: list[int], cents: int
) -> None:
    for price in prices:
        invoice(books, f"{D(price) / 100:.2f}")
    before = ar_balance(books)
    amount = D(cents) / 100
    paid = receive_payment(books["customer"], books["bank"], DAY, amount, books["owner"])
    assert ar_balance(books) == before - amount
    with org_context(books["org"]):
        paid.refresh_from_db()
        credit = CustomerCredit.objects.filter(payment=paid).first()
        assert paid.allocated + (credit.amount if credit else D("0.00")) == amount
