"""K-08-T08 — side-by-side tax statements (Accounting · Adjustments · Tax): every line reconciles
(accounting + adjustments = tax) and each adjustment equals what explains it (Schedule 1
categories, the Schedule 1 total, the G-08 income tax, the one-book lines)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.corptax.provision import confirm
from numo9.corptax.statement_builder import build
from numo9.corptax.statement_side import assert_reconciled
from numo9.corptax.statements import TAX_BS, TAX_IS
from numo9.corptax.versions import compute
from numo9.reports.engine import ReportRow

from .corptax_compliance import build as build_corporation
from .corptax_compliance import load_cases

pytestmark = pytest.mark.django_db
D = Decimal
CASE = next(case for case in load_cases() if case["name"] == "ccpc_on_basic")


@pytest.fixture
def org() -> Any:
    corporation = build_corporation(CASE)
    compute(corporation, 2026)
    confirm(corporation, 2026, number=1, attested=True)
    return corporation


def triples(statement: Any) -> dict[str, list[Decimal | None]]:
    return {row.key: row.values for row in statement.rows}


def every_line_reconciles(statement: Any) -> None:
    for row in statement.rows:
        if row.kind in ("section", "text"):
            continue
        accounting, adjustment, tax = (v or D("0") for v in row.values)
        assert accounting + adjustment == tax, row.key


def test_income_statement_side_by_side(org: Any) -> None:
    statement = build(org, TAX_IS, 2026, "side_by_side")
    found = triples(statement)
    assert found["account:4000"] == [D("200000.00"), D("0.00"), D("200000.00")]
    assert found["account:6010"] == [D("3000.00"), D("-1500.00"), D("1500.00")]
    assert found["account:6500"] == [D("12000.00"), D("-12000.00"), D("0.00")]
    assert found["account:6520"] == [D("0.00"), D("15000.00"), D("15000.00")]
    assert found["account:7000"] == [D("19883.01"), D("-19883.01"), D("0.00")]
    assert found["net_income_for_tax"] == [D("160116.99"), D("18383.01"), D("178500.00")]
    assert found["income_tax"] == [D("0.00"), D("19883.01"), D("19883.01")]
    assert found["net_income_after_tax"] == [D("160116.99"), D("-1500.00"), D("158616.99")]
    every_line_reconciles(statement)
    assert statement.extras["reconciled"] is True
    assert not [a for a in statement.extras["alerts"] if a["level"] == "error"]
    keys = [row.key for row in statement.rows]
    assert keys.index("section:income_taxes") < keys.index("net_income_for_tax")
    drill = next(r for r in statement.rows if r.key == "account:6010").drill
    assert drill is not None
    assert [c and c["book"] for c in drill["columns"]] == ["accounting", None, "tax"]


def test_balance_sheet_side_by_side(org: Any) -> None:
    statement = build(org, TAX_BS, 2026, "side_by_side")
    found = triples(statement)
    every_line_reconciles(statement)
    assert statement.extras["reconciled"] is True
    assert found["current_tax_payable"] == [D("19883.01"), D("0.00"), D("19883.01")]
    assert found["account:1621"] == [D("-12000.00"), D("12000.00"), D("0.00")]
    assert found["ucc:outside"] == [D("0.00"), D("-15000.00"), D("-15000.00")]
    assert found["total:assets"] == found["total:liabilities_and_equity"]
    assert found["total:assets"] == [D("180000.00"), D("-3000.00"), D("177000.00")]
    assert found["current_year_earnings"] == [D("160116.99"), D("-1500.00"), D("158616.99")]
    explained = statement.extras["explanations"]
    assert explained["account:1621"][0]["category"] == "capital_assets_at_ucc"
    assert [e["category"] for e in explained["current_year_earnings"]] == [
        "income_tax_current_year",
        "one_book_entries",
    ]
    assert not [a for a in statement.extras["alerts"] if a["level"] == "error"]


def test_assertion_names_the_line_that_does_not_reconcile() -> None:
    rows = [
        ReportRow("account:6010", "6010 · Meals", values=[D("3000"), D("-1500"), D("1500")]),
        ReportRow("account:6080", "6080 · Office", values=[D("5000"), D("0"), D("4000")]),
        ReportRow("net_income_for_tax", "NI", "total", [D("1"), D("2"), D("3")]),
    ]
    problems = assert_reconciled(rows, {"net_income_for_tax": D("5")})
    assert [p["detail"]["row"] for p in problems] == ["account:6080", "net_income_for_tax"]
    assert {p["code"] for p in problems} == {"tax_statements.unreconciled"}
    assert all(p["level"] == "error" for p in problems)
    assert assert_reconciled(rows[:1], {"account:6010": D("-1500")}) == []
