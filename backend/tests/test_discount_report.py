"""E-07-T07 — discounts captured and missed: bills paid inside the window are captured, a bill
paid late, a part-discounted bill and an unpaid bill past its window are missed (for what wasn't
taken), a window still open isn't missed yet, a window ending outside the period isn't counted;
the sales side counts payments received; totals match the fixture."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.contacts.models import PaymentTerm
from numo9.documents.discount_report import discount_report
from numo9.purchases import bill_payments
from numo9.purchases.bill_posting import approve
from numo9.purchases.models import Bill
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill
from tests.payment_helpers import DAY, fund, payment_books

pytestmark = pytest.mark.django_db
D = Decimal
JUNE = (dt.date(2026, 6, 1), dt.date(2026, 6, 30))
TODAY = dt.date(2026, 7, 15)


@pytest.fixture
def books() -> dict[str, Any]:
    books = payment_books()
    fund(books, "50000.00")
    with org_context(books["org"]):
        books["term"] = PaymentTerm.objects.get(code="2_10_net_30")
    return books


def on_terms(books: dict[str, Any], number: str, price: str, date: dt.date) -> Bill:
    made: Bill = approve(
        bill(books, [("1", price)], supplier_invoice_no=number, terms=books["term"], date=date),
        books["owner"],
    )
    return made


def pay(books: dict[str, Any], paid: Bill, day: dt.date, amount: str) -> None:
    bill_payments.pay_bill(paid, books["bank"], day, D(amount), books["owner"])


def test_captured_and_missed_totals(books: dict[str, Any]) -> None:
    captured = on_terms(books, "R-1", "1000.00", DAY)  # window to 25 Jun; 20.00
    pay(books, captured, DAY + dt.timedelta(days=3), "980.00")
    late = on_terms(books, "R-2", "500.00", DAY)  # 10.00 missed: paid after the window
    pay(books, late, DAY + dt.timedelta(days=12), "500.00")
    half = on_terms(books, "R-3", "200.00", DAY)  # 4.00 offered; part paid in the window
    pay(books, half, DAY, "98.00")  # 4.00 × 98 / 196 = 2.00 taken, 2.00 missed
    on_terms(books, "R-4", "300.00", DAY)  # unpaid past its window: 6.00 missed
    on_terms(books, "R-5", "400.00", dt.date(2026, 6, 25))  # window to 5 Jul: not in June
    report = discount_report(books["org"], "purchase", *JUNE, today=TODAY)
    assert report.captured == D("22.00")
    assert sorted((r.number, r.taken) for r in report.captured_rows) == [
        (captured.number, D("20.00")),
        (half.number, D("2.00")),
    ]
    assert report.missed == D("18.00")
    assert sorted((r.number, r.offered, r.taken, r.missed) for r in report.missed_rows)[0][1:] == (
        D("10.00"),
        D("0.00"),
        D("10.00"),
    )
    assert len(report.missed_rows) == 3
    still_open = discount_report(books["org"], "purchase", *JUNE, today=dt.date(2026, 6, 20))
    assert still_open.missed == D("0.00")  # every June window still open on 20 June
    july = discount_report(
        books["org"], "purchase", dt.date(2026, 7, 1), dt.date(2026, 7, 31), today=TODAY
    )
    assert (july.captured, july.missed) == (D("0.00"), D("8.00"))  # R-5's window ended 5 Jul
    assert report.as_dict()["missed"] == "18.00"


def test_sales_side_counts_payments_received() -> None:
    from numo9.banking.services import create_bank_account
    from numo9.sales.posting import approve as approve_invoice
    from numo9.sales.receipts import receive_payment
    from tests.journal_helpers import people
    from tests.sales_helpers import DAY as SALES_DAY
    from tests.sales_helpers import draft, sales_books

    books = sales_books()
    books.update(people(books["org"]))
    bank = create_bank_account(books["org"], type="chequing", display_name="TD")
    with org_context(books["org"]):
        term = PaymentTerm.objects.get(code="2_10_net_30")
    owed = approve_invoice(
        draft(books, [("1", "1000.00", "sales.ON.standard")], terms=term), books["owner"]
    )
    receive_payment(
        books["customers"]["ON"],
        bank,
        SALES_DAY,
        D("1107.40"),
        books["owner"],
        allocations=[(owed, D("1107.40"))],
    )
    day = SALES_DAY
    report = discount_report(
        books["org"],
        "sales",
        day.replace(day=1),
        day + dt.timedelta(days=30),
        today=day + dt.timedelta(days=60),
    )
    assert report.captured == D("22.60") and report.missed == D("0.00")
