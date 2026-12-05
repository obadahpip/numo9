"""K-08-T03 — tax income statement builder: the tax book's income statement and the book-tax
adjustments grouped by Schedule 1 category (the T2 fixture ledger of G-08-T18)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.corptax.statement_builder import build
from numo9.corptax.statements import TAX_IS

from .asset_helpers import org_with_chart
from .corptax_helpers import journal, t2_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    t2_books(books)
    return books


def values(statement: Any) -> dict[str, Any]:
    return {row.key: row.values for row in statement.rows}


def test_fixture_net_income_for_tax(org: Any) -> None:
    statement = build(org, TAX_IS, 2026, "tax")
    found = values(statement)
    assert found["net_income_for_tax"] == [D("178500.00")]
    assert found["account:4000"] == [D("200000.00")]
    assert found["account:6010"] == [D("1500.00")]  # half of the meals removed
    assert found["account:6520"] == [D("15000.00")]  # CCA instead of amortization
    assert "account:6500" not in found  # book amortization isn't in the tax book
    assert found["total:revenue"] == [D("200000.00")]
    assert found["gross_profit"] == [D("200000.00")]
    assert found["total:operating_expenses"] == [D("21500.00")]
    keys = [row.key for row in statement.rows]
    assert keys.index("section:operating_expenses") < keys.index("account:6010")
    assert "section:income_taxes" not in keys  # nothing booked in the tax book
    assert statement.start.isoformat() == "2026-01-01" and statement.end.isoformat() == (
        "2026-12-31"
    )
    row = next(r for r in statement.rows if r.key == "account:6520")
    assert row.drill is not None and row.drill["book"] == "tax"


def test_adjustments_grouped_by_category(org: Any) -> None:
    extras = build(org, TAX_IS, 2026, "tax").extras
    groups = {g["key"]: g for g in extras["adjustments"]}
    assert set(groups) == {"amortization", "meals_entertainment", "cca"}
    assert (groups["amortization"]["kind"], groups["amortization"]["amount"]) == (
        "addition",
        "12000.00",
    )
    assert groups["amortization"]["schedule1_line"] == "104"
    assert groups["amortization"]["accounts"] == {"6500": "-12000.00"}
    assert groups["meals_entertainment"]["accounts"] == {"6010": "-1500.00"}
    assert (groups["cca"]["kind"], groups["cca"]["accounts"]) == ("deduction", {"6520": "15000.00"})
    assert groups["cca"]["journals"][0]["narration"] == "CCA"
    schedule = extras["schedule1"]
    assert schedule["accounting_net_income"] == "180000.00"
    assert schedule["tax_net_income"] == "178500.00" and schedule["reconciled"] is True
    explained = extras["explanations"]
    assert [e["category"] for e in explained["account:6010"]] == ["meals_entertainment"]
    assert explained["account:6500"][0]["amount"] == "-12000.00"


def test_revenue_difference_is_shown_on_its_line(org: Any) -> None:
    # A tax-only revenue reduction (a reserve deducted for tax) lowers the revenue line.
    journal(
        org,
        [("4000", "2000.00", "0", "tax", "reserves_start"), ("3200", "0", "2000.00", "tax")],
        journal_type="tax_adjustment",
    )
    statement = build(org, TAX_IS, 2026, "tax")
    assert values(statement)["account:4000"] == [D("198000.00")]
    assert values(statement)["net_income_for_tax"] == [D("176500.00")]
    group = next(g for g in statement.extras["adjustments"] if g["key"] == "reserves_start")
    assert group["kind"] == "deduction" and group["accounts"] == {"4000": "-2000.00"}


def test_other_year_is_empty() -> None:
    org = org_with_chart()
    statement = build(org, TAX_IS, 2025, "tax")
    assert values(statement)["net_income_for_tax"] == [D("0.00")]
    assert statement.extras["adjustments"] == []
