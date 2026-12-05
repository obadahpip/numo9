"""H-12-T14 — the margins & pricing fixture set: tests/fixtures/inventory/pricing/margins.yaml (6
scenarios through the real margin service on fresh books: sales facts, variable cost rules, the
Formula Registry defaults) and scenarios.yaml (10 projections through the pure engine with the
CM formula of the registry), every figure worked by hand and reproduced exactly. Acceptance of the
deliverable: contribution margin = revenue − variable costs (COGS + other variable costs) on every
fixture row and total; a scenario does not change live prices until applied (end-to-end case)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.formulas import services as formulas
from numo9.inventory.margins import MarginQuery, MarginRow, margins, money
from numo9.inventory.price_scenarios import LineInput, project_line
from numo9.inventory.pricing_formulas import CM_KEY
from tests.pricing_helpers import cost_rule, fact, pricing_books

D = Decimal
FIXTURES = Path(__file__).parent / "fixtures" / "inventory" / "pricing"
COUNTS = {"margins": 6, "scenarios": 10}
MARGIN_FIELDS = (
    "units", "revenue", "cogs", "gross_profit", "gm_pct", "variable_costs", "cm", "cm_pct",
    "price_per_unit", "gp_per_unit", "cm_per_unit",
)  # fmt: skip


def _load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((FIXTURES / f"{name}.yaml").read_text())
    return data


def _cases(name: str) -> list[Any]:
    return [pytest.param(s, id=s["name"].split(" ")[0]) for s in _load(name)["scenarios"]]


def _dec(value: Any) -> Decimal | None:
    return None if value is None else D(str(value))


def test_fixture_set_has_the_planned_scenarios() -> None:
    for name, count in COUNTS.items():
        data = _load(name)
        assert len(data["scenarios"]) == count, name
        assert str(data["review"]).startswith("pending")


def _label(row: MarginRow) -> str:
    return row.code or row.name or "-"


@pytest.mark.django_db
@pytest.mark.parametrize("case", _cases("margins"))
def test_margin_fixture(case: dict[str, Any]) -> None:
    books = pricing_books()
    for item, day, qty, revenue, cogs, where, customer, kind in case["facts"]:
        fact(books, item, day, qty, revenue, cogs, where=where, customer=customer, kind=kind)
    for rule in case["rules"]:
        fields = dict(rule)
        fields["value"] = D(str(fields["value"]))
        cost_rule(books, **fields)
    query = case["query"]
    result = margins(
        books["org"],
        MarginQuery(
            dt.date.fromisoformat(str(query["from"])),
            dt.date.fromisoformat(str(query["to"])),
            group=query["group"],
        ),
    )
    rows = {_label(r): r for r in result.rows}
    for row in [*result.rows, result.totals]:
        assert row.cm == row.revenue - row.cogs - row.variable_costs  # the acceptance rule
    for label, expected in case["expect"].items():
        row = result.totals if label == "totals" else rows[label]
        for field, value in expected.items():
            if field == "costs":
                assert {k: str(v) for k, v in row.costs.items()} == value, (label, field)
                continue
            got = getattr(row, field)
            assert got == _dec(value), (label, field, got, value)


@pytest.mark.django_db
@pytest.mark.parametrize("case", _cases("scenarios"))
def test_scenario_fixture(case: dict[str, Any]) -> None:
    given = case["line"]
    rules = [(basis, D(str(value))) for basis, value in case["rules"]]

    def costs(units: Decimal, revenue: Decimal, cogs: Decimal) -> dict[str, Decimal]:
        base = {"amount": units, "pct_revenue": revenue, "pct_cost": cogs}
        return {
            f"rule{n}": value * base[basis] / (1 if basis == "amount" else 100)
            for n, (basis, value) in enumerate(rules)
        }

    cm_formula = formulas.require(CM_KEY, on=dt.date(2026, 11, 1))

    def cm(revenue: Decimal, cogs: Decimal, variable: Decimal) -> Decimal:
        return formulas.evaluate_version(cm_formula, {"R": revenue, "C": cogs, "V": variable}).value

    result = project_line(
        LineInput(
            item_id=1,
            current_price=_dec(given.get("current_price")),
            change_type=given["change_type"],
            change_value=D(str(given["change_value"])),
            elasticity=D(str(given.get("elasticity", "0"))),
            rounding=str(given.get("rounding", "none")),
            expected_units=_dec(given.get("expected_units")),
            baseline_units=D(str(given["baseline_units"])),
            baseline_revenue=D(str(given["baseline_revenue"])),
            baseline_cogs=D(str(given["baseline_cogs"])),
            unit_cost=_dec(given.get("unit_cost")),
        ),
        costs,
        cm,
    )
    expected = case["expect"]
    assert result.price == _dec(expected["price"])
    assert result.units == D(str(expected["units"]))
    assert result.revenue == D(str(expected["revenue"]))
    for field in ("cogs", "variable_costs", "cm"):
        if field in expected:
            assert getattr(result, field) == D(str(expected[field])), field
    assert sorted(result.flags) == sorted(expected["flags"])
    assert result.cm == money(result.revenue - result.cogs - result.variable_costs)


@pytest.mark.django_db
def test_end_to_end_live_prices_change_only_when_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    """Margins → scenario (+5 %) → preview → the live price is still 120 → apply from Jan 4 →
    120 on Jan 3, 126 from Jan 4 (deliverable acceptance, Project_Phases)."""
    from numo9.inventory.price_scenarios import create_scenario
    from numo9.inventory.pricing_apply import apply_preview, apply_scenario
    from numo9.items.pricing import resolve_price
    from numo9.tenancy.context import org_context
    from tests.pricing_helpers import oct_, scenario_books

    monkeypatch.setattr(
        "numo9.inventory.pricing_apply._today", lambda organisation: dt.date(2026, 12, 1)
    )
    books = scenario_books()
    org = books["org"]
    with org_context(org):
        scenario = create_scenario(
            org, name="Rise", item_ids=[books["chair"].pk], change_value=D("5"),
            baseline=(oct_(1), oct_(31)), today=dt.date(2026, 12, 1),
        )  # fmt: skip
    preview = apply_preview(scenario, books["retail"], dt.date(2027, 1, 4), books["owner"])
    assert preview["rows"][0]["new_price"] == "126.00"
    assert resolve_price(books["chair"], on=dt.date(2027, 1, 4)).price == D("120")
    apply_scenario(scenario, books["retail"], dt.date(2027, 1, 4), books["owner"])
    assert resolve_price(books["chair"], on=dt.date(2027, 1, 3)).price == D("120")
    assert resolve_price(books["chair"], on=dt.date(2027, 1, 4)).price == D("126")
