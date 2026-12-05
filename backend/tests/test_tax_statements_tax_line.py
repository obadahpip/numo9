"""K-08-T04 — the income-tax line comes from the G-08 computation: 0.00 without one, the latest
draft labelled "draft estimate", then the confirmed version (= G-08 total tax); net income after
tax = net income for tax − income tax. The T2 fixture corporation of G-08-T18."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.corptax.feed import confirmed_tax, tax_line
from numo9.corptax.provision import confirm
from numo9.corptax.statement_builder import build
from numo9.corptax.statements import TAX_IS
from numo9.corptax.versions import compute

from .corptax_compliance import build as build_corporation
from .corptax_compliance import load_cases

pytestmark = pytest.mark.django_db
D = Decimal
CASE = next(case for case in load_cases() if case["name"] == "ccpc_on_basic")


@pytest.fixture
def org() -> Any:
    return build_corporation(CASE)


def rows(org: Any) -> dict[str, Any]:
    return {row.key: row for row in build(org, TAX_IS, 2026, "tax").rows}


def test_no_computation_shows_zero(org: Any) -> None:
    statement = build(org, TAX_IS, 2026, "tax")
    found = {row.key: row for row in statement.rows}
    assert found["income_tax"].values == [D("0.00")]
    assert found["income_tax"].label == "Income tax — not computed yet"
    assert found["net_income_after_tax"].values == [D("178500.00")]
    assert statement.extras["tax_line"]["status"] == "none"
    assert [a["code"] for a in statement.extras["alerts"]] == ["tax_statements.no_computation"]


def test_draft_is_labelled(org: Any) -> None:
    compute(org, 2026)
    statement = build(org, TAX_IS, 2026, "tax")
    found = {row.key: row for row in statement.rows}
    assert found["income_tax"].values == [D("19883.01")]
    assert found["income_tax"].label == "Income tax — draft estimate"
    line = statement.extras["tax_line"]
    assert (line["status"], line["version"], line["stale"]) == ("draft", 1, False)
    assert statement.extras["alerts"][0]["code"] == "tax_statements.draft_estimate"
    assert statement.extras["alerts"][0]["level"] == "warning"


def test_confirmed_tax_line_equals_g08_total(org: Any) -> None:
    compute(org, 2026)
    confirm(org, 2026, number=1, attested=True)
    fed = confirmed_tax(org, 2026)
    assert fed is not None
    found = rows(org)
    assert found["income_tax"].values == [fed.income_tax] == [D(CASE["expected"]["total_tax"])]
    assert found["income_tax"].label == "Income tax (computed)"
    assert found["net_income_for_tax"].values == [D("178500.00")]  # provision: accounting only
    assert found["net_income_after_tax"].values == [D("158616.99")]
    line = tax_line(org, 2026)
    assert (line.status, line.stale, line.version) == ("confirmed", False, 1)
    assert line.net_income_for_tax == D("178500.00") and line.loss_applied == D("8500.00")
    assert line.taxable_income == D("170000.00") and line.current_tax_payable == D("1883.01")
    assert line.federal["small_business"]["tax"] == "15300.00"
    assert [(p["province"], p["total"]) for p in line.provinces] == [("ON", "4583.01")]
    assert line.due_date == "2027-03-31" and line.confirmed_at is not None
    # A newer draft keeps the confirmed figure on the line, marked stale.
    compute(org, 2026, loss_to_apply=D("0.00"))
    again = tax_line(org, 2026)
    assert again.status == "confirmed" and again.amount == D("19883.01")
    assert again.stale and "newer_draft" in again.stale_reasons
