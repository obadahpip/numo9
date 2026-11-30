"""K-07-T05 — the book-aware ledger query layer (``numo9.ledger.balances``).

Acceptance: one rule for the books — accounting = both + accounting lines, tax = both + tax lines,
an unknown book refused; posted and reversed entries count, drafts never; ``only_in`` reads the
book-tax differences; the report aggregation, trial balance and year-end balances read through
it (their own tests stay green, run with this change) and no report module filters lines by book
by itself any more.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from numo9.ledger import balances
from numo9.ledger.balances import UnknownBook, line_books, only_in
from numo9.ledger.models import JournalCategory
from numo9.ledger.services import post_journal, reverse, save_draft
from numo9.ledger.trial_balance import trial_balance
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.reports import aggregation
from numo9.reports.engine import ReportError
from numo9.reports.parameters import DateRange, book_filter
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.ledger_helpers import account

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    with org_context(org):
        found: dict[str, Any] = {
            "org": org,
            "bank": account(org, "1000", "Chequing", subtype="bank"),
            "equip": account(org, "1500", "Equipment", subtype="fixed_asset"),
            "accum": account(org, "1550", "Accumulated", subtype="accumulated_amortisation"),
            "sales": account(org, "4000", "Sales", subtype="revenue"),
            "amort": account(org, "5400", "Amortization", subtype="amortisation"),
        }

        def post(lines: list[LineSpec], **extra: Any) -> Any:
            return post_journal(
                JournalSpec(date=dt.date(2026, 6, 30), lines=lines, **extra), user=None
            )

        post([LineSpec(found["bank"], debit=D("500")), LineSpec(found["sales"], credit=D("500"))])
        post(  # accounting-only amortization
            [
                LineSpec(found["amort"], debit=D("30"), book="accounting"),
                LineSpec(found["accum"], credit=D("30"), book="accounting"),
            ]
        )
        post(  # tax-only CCA
            [
                LineSpec(found["amort"], debit=D("45"), book="tax", tax_category="cca"),
                LineSpec(found["accum"], credit=D("45"), book="tax"),
            ],
            journal_type=JournalCategory.TAX_ADJUSTMENT,
        )
        wrong = post(
            [LineSpec(found["bank"], debit=D("7")), LineSpec(found["sales"], credit=D("7"))]
        )
        reverse(wrong, user=None)  # posted + reversal: nets to zero
        save_draft(  # a draft never counts
            JournalSpec(
                date=dt.date(2026, 6, 30),
                lines=[
                    LineSpec(found["bank"], debit=D("999")),
                    LineSpec(found["sales"], credit=D("999")),
                ],
            ),
            user=None,
        )
    return found


def test_line_books_rule() -> None:
    assert line_books("accounting") == ["both", "accounting"]
    assert line_books("tax") == ["both", "tax"]
    assert only_in("tax") == ["tax"]
    for bad in ("both", "", "Tax", "side_by_side"):
        with pytest.raises(UnknownBook):
            line_books(bad)
    with pytest.raises(ReportError) as raised:
        book_filter("both")
    assert raised.value.code == "reports.book.unknown"


def test_balances_per_book(books: dict[str, Any]) -> None:
    b = books
    with org_context(b["org"]):
        accounting = balances.balances("accounting")
        tax = balances.balances("tax")
        assert accounting[b["amort"].pk] == D("30.00") and tax[b["amort"].pk] == D("45.00")
        assert accounting[b["sales"].pk] == tax[b["sales"].pk] == D("-500.00")
        assert accounting[b["bank"].pk] == D("500.00")  # draft and reversed pair excluded
        assert sum(accounting.values()) == sum(tax.values()) == 0
        differences = balances.balances("tax", one_book_only=True)
        assert differences == {b["amort"].pk: D("45.00"), b["accum"].pk: D("-45.00")}
        assert balances.totals("accounting", accounts=[b["amort"].pk]) == {
            b["amort"].pk: (D("30.00"), D("0.00"))
        }
        assert balances.balances("accounting", as_of=dt.date(2026, 6, 29)) == {}
        # Outside the tenant context, naming the organisation.
    assert balances.balances("tax", organisation=b["org"]) == tax


def test_reports_and_trial_balance_read_through_the_layer(books: dict[str, Any]) -> None:
    june = DateRange(dt.date(2026, 6, 1), dt.date(2026, 6, 30), "custom")
    with org_context(books["org"]):
        for book in ("accounting", "tax"):
            moves = aggregation.period_movements([june], book=book)
            assert moves == balances.period_movements([june], book=book)
            closing = aggregation.balances_at([dt.date(2026, 6, 30)], book=book)
            assert {k: v[0] for k, v in closing.items() if v[0]} == balances.balances(book)
            tb = trial_balance(book)
            assert {r.account_id: r.balance for r in tb.rows} == balances.balances(book)
            assert tb.balanced
        with pytest.raises(ReportError):
            aggregation.period_movements([june], book="both")


def test_no_report_module_filters_lines_by_book_itself() -> None:
    """Every report reads the books through ``numo9.ledger.balances`` (K-07-T05)."""
    root = Path(__file__).resolve().parents[1] / "numo9" / "reports"
    # models.py is skipped: its book__in is a check constraint on a person's book choice (K-07-T15),
    # not a filter on journal lines.
    offenders = [
        p.name
        for p in root.glob("*.py")
        if p.name != "models.py" and "book__in" in p.read_text(encoding="utf-8")
    ]
    assert offenders == []
