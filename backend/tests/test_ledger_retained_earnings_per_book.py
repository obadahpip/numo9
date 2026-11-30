"""K-07-T06 — retained earnings per book at year end (C-06 extension, ADR-0008 §3).

Fixture over two fiscal years, the books differing by an accounting-only amortization and a
tax-only CCA claim (tax adjustment journals with their category):

=========  ==============  ===========  =========================================
year       accounting NI   tax NI       differences
=========  ==============  ===========  =========================================
2026       25,000.00       23,500.00    amortization 3,000 (acc.) · CCA 4,500 (tax)
2027       10,000.00       11,200.00    amortization 3,000 (acc.) · CCA 1,800 (tax)
=========  ==============  ===========  =========================================

Acceptance: after each year-end roll the Retained earnings account holds each book's own
cumulative result (accounting 25,000 then 35,000; tax 23,500 then 34,700); the year-end summary
gives opening RE, net income, closing RE and the closing journal per book; the close's audit event
records both books; the balance sheet's earnings per book agree; reopening the second year puts
each book's RE back to the first year's.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.ledger.balances import retained_earnings
from numo9.ledger.models import Account, JournalCategory
from numo9.ledger.period_close import close_year, reopen, year_end_summary
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.reports.statements import earnings_at
from numo9.tenancy.context import org_context
from tests.period_close_helpers import close_books

pytestmark = pytest.mark.django_db
D = Decimal
FYE1, FYE2 = dt.date(2026, 12, 31), dt.date(2027, 12, 31)


def _post(
    books: dict[str, Any], day: dt.date, debit: str, credit: str, amount: str, **kw: Any
) -> Any:
    book = kw.pop("book", "both")
    category = kw.pop("category", None)
    with org_context(books["org"]):
        return post_journal(
            JournalSpec(
                date=day,
                lines=[
                    LineSpec(books[debit], debit=D(amount), book=book, tax_category=category),
                    LineSpec(books[credit], credit=D(amount), book=book),
                ],
                **kw,
            ),
            user=books["adviser"],
        )


def _year(books: dict[str, Any], year: int, sales: str, costs: str, amort: str, cca: str) -> None:
    _post(books, dt.date(year, 3, 1), "bank", "revenue", sales)
    _post(books, dt.date(year, 4, 1), "expense", "bank", costs)
    _post(books, dt.date(year, 12, 20), "amort", "accum", amort, book="accounting")
    _post(
        books,
        dt.date(year, 12, 20),
        "cca",
        "accum",
        cca,
        book="tax",
        category="cca",
        journal_type=JournalCategory.TAX_ADJUSTMENT,
    )


@pytest.fixture
def books() -> dict[str, Any]:
    books = close_books()
    with org_context(books["org"]):
        expenses = Account.objects.filter(type="expense", require_contact=False).order_by("code")
        books["amort"], books["cca"] = expenses[1], expenses[2]
        books["accum"] = (
            Account.objects.filter(type="asset", require_contact=False)
            .exclude(subtype="bank")
            .order_by("code")
            .first()
        )
    _year(books, 2026, "40000", "12000", "3000", "4500")
    _year(books, 2027, "30000", "17000", "3000", "1800")
    return books


def re(books: dict[str, Any], book: str, day: dt.date) -> Decimal:
    with org_context(books["org"]):
        return retained_earnings(book, day)


def test_two_year_ends_keep_one_retained_earnings_per_book(books: dict[str, Any]) -> None:
    org = books["org"]
    open_year = year_end_summary(org, FYE1)
    assert open_year["accounting"]["net_income"] == D("25000.00")
    assert open_year["tax"]["net_income"] == D("23500.00")
    assert open_year["tax"]["closing_entry"] is None

    close_year(org, FYE1, books["owner"])
    assert (re(books, "accounting", FYE1), re(books, "tax", FYE1)) == (D("25000"), D("23500"))
    with org_context(org):
        meta = AuditEvent.objects.filter(action="ledger.period.closed").latest("created_at").meta
    assert meta["net_income"] == {"accounting": "25000.00", "tax": "23500.00"}
    assert meta["retained_earnings"] == {"accounting": "25000.00", "tax": "23500.00"}

    second = close_year(org, FYE2, books["owner"])
    summary = year_end_summary(org, FYE2)
    assert {b: (s["opening"], s["net_income"], s["closing"]) for b, s in summary.items()} == {
        "accounting": (D("25000.00"), D("10000.00"), D("35000.00")),
        "tax": (D("23500.00"), D("11200.00"), D("34700.00")),
    }
    assert summary["tax"]["closing_entry"] == second.tax_entry
    assert summary["accounting"]["closing_entry"] == second.accounting_entry
    # The balance sheet's earnings per book agree with the account (nothing left in the year).
    with org_context(org):
        assert earnings_at(org, [FYE2], "accounting") == [D("35000.00")]
        assert earnings_at(org, [FYE2], "tax") == [D("34700.00")]

    reopen(second, books["adviser"], "Audit adjustment")
    assert (re(books, "accounting", FYE2), re(books, "tax", FYE2)) == (D("25000"), D("23500"))
    assert year_end_summary(org, FYE2)["tax"]["net_income"] == D("11200.00")


def test_closing_lines_stay_in_their_own_book(books: dict[str, Any]) -> None:
    row = close_year(books["org"], FYE1, books["owner"])
    assert row.accounting_entry is not None and row.tax_entry is not None
    with org_context(books["org"]):
        assert {line.book for line in row.accounting_entry.lines.all()} == {"accounting"}
        assert {line.book for line in row.tax_entry.lines.all()} == {"tax"}
        assert row.tax_entry.journal_type == JournalCategory.CLOSING
