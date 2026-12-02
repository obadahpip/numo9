"""K-04-T04 — budget vs actual query with variance and the favourable flag by account type.

Acceptance: variance = actual − budget (every row and the totals). Also: natural sign (revenue
credits, expense debits), the assessment by account type — revenue above budget and expenses
below budget favourable, zero on budget — as a word, unbudgeted actuals listed with a zero budget,
the range clipping both figures, the project dimension (filter and per-project rows), the
budget's book only, posted lines only, net income.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.budgets.variance import assess, budget_vs_actual, variance_pct
from numo9.tenancy.context import org_context
from tests.budget_helpers import budget, bva_books

pytestmark = pytest.mark.django_db
D = Decimal
Q1: dict[str, Any] = {"date_from": dt.date(2026, 1, 1), "date_to": dt.date(2026, 3, 31)}


@pytest.fixture
def books() -> dict[str, Any]:
    return bva_books()


def _by_code(result: Any) -> dict[str, Any]:
    return {row.account.code: row for row in result.rows}


def test_variance_is_actual_minus_budget(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        result = budget_vs_actual(books["budget"], **Q1)
    rows = _by_code(result)
    expected = {
        "4000": (D("32000"), D("31500"), "unfavourable"),
        "5100": (D("3000"), D("2750"), "favourable"),
        "6100": (D("7500"), D("7500"), "on_budget"),
        "6200": (D("0"), D("300"), "unfavourable"),
    }
    assert list(rows) == ["4000", "5100", "6100", "6200"]  # revenue first, by code
    for code, (planned, actual, assessment) in expected.items():
        row = rows[code]
        assert (row.budget, row.actual) == (planned, actual)
        assert row.variance == row.actual - row.budget
        assert row.assessment == assessment
    for row in result.rows:
        assert row.variance == row.actual - row.budget
    assert rows["4000"].variance == D("-500") and rows["4000"].assessment == "unfavourable"
    assert rows["4000"].variance_pct == D("-1.6") and rows["6200"].variance_pct is None
    assert rows["6100"].favourable is None and rows["5100"].favourable is True


def test_totals_and_net_income(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        result = budget_vs_actual(books["budget"], **Q1)
    assert (result.revenue.budget, result.revenue.actual) == (D("32000"), D("31500"))
    assert (result.expenses.budget, result.expenses.actual) == (D("10500"), D("10550"))
    net = result.net
    assert (net.budget, net.actual, net.variance) == (D("21500"), D("20950"), D("-550"))
    assert net.variance == net.actual - net.budget and net.assessment == "unfavourable"


def test_whole_year_by_default(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        rows = _by_code(budget_vs_actual(books["budget"]))
    assert (rows["4000"].budget, rows["4000"].actual) == (D("42000"), D("41499"))


def test_project_filter_and_rows_per_project(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        reno = budget_vs_actual(books["budget"], project=books["reno"], **Q1)
        split = budget_vs_actual(books["budget"], by_project=True, **Q1)
    only = reno.rows
    assert len(only) == 1 and only[0].project == books["reno"]
    assert (only[0].budget, only[0].actual, only[0].variance) == (D("2000"), D("1200"), D("-800"))
    assert only[0].assessment == "unfavourable"
    sales = [row for row in split.rows if row.account.code == "4000"]
    assert [(r.project.code if r.project else None, r.budget, r.actual) for r in sales] == [
        (None, D("30000"), D("30300")),
        ("RENO-24", D("2000"), D("1200")),
    ]


def test_tax_book_budget_reads_the_tax_book(books: dict[str, Any]) -> None:
    tax = budget(books["org"], "Tax plan", book="tax")
    with org_context(books["org"]):
        rows = _by_code(budget_vs_actual(tax, **Q1))
        accounting = _by_code(budget_vs_actual(books["budget"], **Q1))
    assert rows["6100"].actual == D("7400")  # the accounting-only accrual is out
    assert accounting["6100"].actual == D("7500")


def test_assess_and_percent_rules() -> None:
    assert assess("revenue", D("1")) == "favourable"
    assert assess("revenue", D("-1")) == "unfavourable"
    assert assess("expense", D("-1")) == "favourable"
    assert assess("expense", D("1")) == "unfavourable"
    assert assess("net", D("1")) == "favourable"
    assert assess("expense", D("0")) == "on_budget"
    assert variance_pct(D("50"), D("200")) == D("25.0")
    assert variance_pct(D("-50"), D("-200")) == D("-25.0")
    assert variance_pct(D("5"), D("0")) is None
