"""H-13-T06 — KPI evaluation service: period, compare period, n/a with reason, cache per period.

Acceptance: the fixture KPIs are computed exactly. October books (``tests.kpi_helpers``) with fixed
costs mapped (Premises + the amortization group: 350.00) and freight as a variable cost (variable
costs 85.00 + 40.00): R 1,000.00, C 85.00, V 125.00, AI 1,295.00 / 31, N 31, U 16, O 12, RU 21,
S 6, T 47, F 350.00 —
gross margin 915 / 1,000 = 91.5 %; contribution margin 875 / 1,000 = 87.5 %; GMROI 915 × 31 / 1,295
= 21.90; turnover 85 × 31 / 1,295 = 2.03; DIO 1,295 / 85 = 15.2 days; sell-through 16 / 33 = 48.5 %;
stock-out rate 6 / 47 = 12.8 %; break-even 350 / (875 / 16) = 6 units; margin of safety
(1,000 − 400) / 1,000 = 60.0 %."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.formulas import services as formulas
from numo9.kpis import evaluation
from numo9.kpis.evaluation import Period, evaluate, evaluate_period
from numo9.kpis.models import KpiDefinition, KpiThreshold
from numo9.ledger.services import post_journal
from numo9.tenancy.context import org_context
from tests.journal_helpers import pay
from tests.kpi_helpers import OCT, kpi_books, map_cost

pytestmark = pytest.mark.django_db
OCTOBER = Period(*OCT)
EXPECTED = {
    "gross_margin_pct": "91.5", "contribution_margin_pct": "87.5", "gmroi": "21.90",
    "inventory_turnover": "2.03", "dio": "15.2", "sell_through_pct": "48.5",
    "stockout_rate_pct": "12.8", "break_even_units": "6", "margin_of_safety_pct": "60.0",
}  # fmt: skip


@pytest.fixture
def books() -> dict[str, Any]:
    books = kpi_books()
    map_cost(books, "fixed", account="premises")
    map_cost(books, "fixed", subtype="amortisation")
    map_cost(books, "variable", account="freight")
    return books


def values(body: dict[str, Any]) -> dict[str, Any]:
    return {k.rsplit(".", 1)[1]: v["value"] for k, v in body["kpis"].items()}


def test_fixture_kpis_are_exact(books: dict[str, Any]) -> None:
    body = evaluate_period(books["org"], "inventory", *OCT)
    assert values(body) == EXPECTED
    margin = body["kpis"]["kpi.inventory.gross_margin_pct"]
    assert Decimal(margin["exact"]) == Decimal("91.5")
    assert margin["formula"]["expression"] == "(R - C) / R * 100"
    assert margin["formula"]["is_default"] is True and margin["formula"]["version"] == 1
    assert [(i["name"], i["source"], i["value"]) for i in margin["inputs"]] == [
        ("R", "revenue", "1000.00"), ("C", "cogs", "85.00"),
    ]  # fmt: skip
    assert margin["inputs"][0]["href"].startswith(f"/o/{books['org'].public_id}/reports/")


def test_missing_mapping_is_na_with_the_action() -> None:
    books = kpi_books()  # nothing mapped
    body = evaluate_period(books["org"], "inventory", *OCT)
    for key in ("break_even_units", "margin_of_safety_pct"):
        kpi = body["kpis"][f"kpi.inventory.{key}"]
        assert kpi["value"] is None and kpi["reason"] == "kpis.fixed_costs_unmapped"
        assert kpi["action"] == "map_costs" and kpi["message"]
    assert values(body)["gross_margin_pct"] == "91.5"


def test_a_period_without_data_is_na_never_zero(books: dict[str, Any]) -> None:
    body = evaluate_period(books["org"], "inventory", dt.date(2026, 1, 1), dt.date(2026, 1, 31))
    kpis = {k.rsplit(".", 1)[1]: v for k, v in body["kpis"].items()}
    assert all(v["value"] is None for v in kpis.values())
    assert kpis["gross_margin_pct"]["reason"] == "kpis.no_data"
    dio = kpis["dio"]  # N = 31 isn't 0: a division by zero naming the inputs that are
    assert dio["reason"] == "kpis.division_by_zero"
    assert "cost of sales" in dio["message"] and "average inventory value" in dio["message"]


def test_compare_change_thresholds_and_trend(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        KpiThreshold.objects.create(
            organisation=org,
            kpi=KpiDefinition.objects.get(key="kpi.inventory.stockout_rate_pct"),
            target=Decimal("5"),
            alert=Decimal("10"),
        )
    september = Period(dt.date(2026, 9, 1), dt.date(2026, 9, 30))
    grid = evaluate(org, "inventory", OCTOBER, september, trend=3)
    rows = {r["key"].rsplit(".", 1)[1]: r for r in grid["kpis"]}
    assert grid["period"] == {"from": "2026-10-01", "to": "2026-10-31"}
    stockouts = rows["stockout_rate_pct"]
    assert (stockouts["status"], stockouts["threshold"]["target"]) == ("alert", "5.0")
    # September: the chair stocked all 30 days, no stock-out → 0.0 %; change +12.8 points.
    assert (stockouts["compare"]["value"], stockouts["change"]) == ("0.0", "12.8")
    margin = rows["gross_margin_pct"]
    assert margin["compare"]["reason"] == "kpis.no_data" and margin["change"] is None
    assert margin["status"] is None and margin["threshold"] is None
    assert [(t["from"], t["value"]) for t in margin["trend"]] == [
        ("2026-08-01", None), ("2026-09-01", None), ("2026-10-01", "91.5"),
    ]  # fmt: skip


def test_client_formula_wins_and_unbound_inputs_are_na(books: dict[str, Any]) -> None:
    org = books["org"]
    author = User.objects.create_user("ana@maple.ca", name="Ana")
    inputs = [{"name": "R", "label": "Revenue", "unit": "CAD", "sample": "100"},
              {"name": "C", "label": "COGS", "unit": "CAD", "sample": "60"}]  # fmt: skip
    with org_context(org):
        draft = formulas.create_draft(
            key="kpi.inventory.gross_margin_pct", name="Client gross margin",
            expression="(R - C) / C * 100", inputs=inputs, effective_from=dt.date(2026, 1, 1),
            source_note="Client manual p. 12", organisation=org, user=author,
        )  # fmt: skip
        formulas.approve(draft, books["owner"])
    margin = evaluate_period(org, "inventory", *OCT)["kpis"]["kpi.inventory.gross_margin_pct"]
    assert margin["value"] == "1076.5"  # markup on cost: 915 / 85
    assert margin["formula"]["is_default"] is False and margin["formula"]["scope"] == "organisation"
    with org_context(org):
        other = formulas.create_draft(
            key="kpi.inventory.dio", name="Client DIO", expression="X * 2",
            inputs=[{"name": "X", "label": "Unknown", "unit": "", "sample": "1"}],
            effective_from=dt.date(2026, 1, 1), organisation=org, user=author,
        )  # fmt: skip
        formulas.approve(other, books["owner"])
    dio = evaluate_period(org, "inventory", *OCT)["kpis"]["kpi.inventory.dio"]
    assert dio["value"] is None and dio["reason"] == "kpis.unbound_input"


def test_cache_per_period_refreshes_after_a_posting(
    books: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    real = evaluation._kpi

    def counted(definition: Any, ctx: Any) -> dict[str, Any]:
        calls.append(definition.key)
        return real(definition, ctx)

    monkeypatch.setattr(evaluation, "_kpi", counted)
    org = books["org"]
    first = evaluate_period(org, "inventory", *OCT)
    assert evaluate_period(org, "inventory", *OCT) == first and len(calls) == 9  # cached
    with org_context(org):
        post_journal(pay(books["ar"], books["sales"], "1000.00", dt.date(2026, 10, 20)), user=None)
    again = evaluate_period(org, "inventory", *OCT)
    assert len(calls) == 18
    assert values(again)["gross_margin_pct"] == "95.8"  # 1,915 / 2,000 = 95.75 → half up
