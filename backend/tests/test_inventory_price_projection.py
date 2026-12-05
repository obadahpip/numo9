"""H-12-T06: the scenario projection engine — price change → units via elasticity → revenue,
variable costs, CM; units floored at 0; rounding to price points. Figures worked by hand (the
formulas of numo9.inventory.price_scenarios) on the October fixture; property: elasticity 0 ⇒
units unchanged, and a scenario that changes nothing projects the baseline."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.inventory.price_scenarios import (
    LineInput,
    create_scenario,
    new_price,
    project_line,
    project_scenario,
    project_units,
    round_price,
)
from numo9.inventory.pricing_models import PriceScenarioLine
from numo9.tenancy.context import org_context
from tests.pricing_helpers import oct_, scenario_books

D = Decimal


def no_costs(units: Decimal, revenue: Decimal, cogs: Decimal) -> dict[str, Decimal]:
    return {}


@pytest.mark.parametrize(
    ("price", "rule", "expected"),
    [
        ("108.00", "99", "107.99"), ("108.60", "99", "108.99"), ("108.48", "99", "107.99"),
        ("108.49", "99", "108.99"),
        ("108.50", "99", "108.99"), ("0.30", "99", "0.99"), ("0", "99", "0.00"),
        ("64.97", "95", "64.95"), ("12.024", "05", "12.00"), ("12.025", "05", "12.05"),
        ("949.50", "whole", "950.00"), ("0.40", "whole", "1.00"), ("10.005", "none", "10.01"),
        ("-3", "none", "0.00"),
    ],
)  # fmt: skip
def test_rounding_to_price_points(price: str, rule: str, expected: str) -> None:
    assert round_price(D(price), rule) == D(expected)


def test_new_price_by_change_type() -> None:
    assert new_price(D("120"), "pct", D("-10"), None) == D("108")
    assert new_price(D("120"), "amount", D("-130"), None) == 0  # never below 0
    assert new_price(None, "target_price", D("64.99"), None) == D("64.99")
    assert new_price(D("90"), "target_margin", D("40"), D("66.40")) == D("66.40") / D("0.6")
    assert new_price(D("90"), "target_margin", D("40"), None) is None
    assert new_price(None, "pct", D("5"), None) is None


def test_units_follow_elasticity_and_are_floored_at_zero() -> None:
    assert project_units(D(14), D(120), D("107.99"), D("-1.5")) == (D("16.1018"), False)
    assert project_units(D(10), D(90), D("180"), D("-2")) == (D(0), True)  # +100 % × −2
    assert project_units(D(10), D(0), D("5"), D("-2")) == (D(10), False)  # no current price
    floored = project_line(
        LineInput(1, D(90), "pct", D("100"), D("-2"), baseline_units=D(10),
                  baseline_revenue=D("900"), baseline_cogs=D("450")),
        no_costs,
    )  # fmt: skip
    assert floored.flags == {"units_floored"} and floored.units == 0 and floored.revenue == 0


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    units=st.decimals(min_value=0, max_value=100000, places=4),
    current=st.decimals(min_value=D("0.01"), max_value=100000, places=2),
    change=st.decimals(min_value=D("-99"), max_value=500, places=2),
    kind=st.sampled_from(["pct", "amount", "target_price"]),
    rounding=st.sampled_from(["none", "99", "95", "05", "whole"]),
)
def test_elasticity_zero_keeps_units(
    units: Decimal, current: Decimal, change: Decimal, kind: str, rounding: str
) -> None:
    value = change if kind != "target_price" else abs(change)
    line = LineInput(
        1, current, kind, value, D(0), rounding, baseline_units=units,
        baseline_revenue=(units * current).quantize(D("0.01")), baseline_cogs=D(0),
    )  # fmt: skip
    result = project_line(line, no_costs)
    assert result.units == units.quantize(D("0.0001"))
    assert "units_floored" not in result.flags


@settings(max_examples=40, deadline=None)
@given(
    units=st.decimals(min_value=D("0.0001"), max_value=10000, places=4),
    revenue=st.decimals(min_value=0, max_value=1000000, places=2),
    cogs=st.decimals(min_value=0, max_value=1000000, places=2),
    elasticity=st.decimals(min_value=-50, max_value=50, places=2),
)
def test_no_change_projects_the_baseline(
    units: Decimal, revenue: Decimal, cogs: Decimal, elasticity: Decimal
) -> None:
    line = LineInput(1, D("19.99"), "pct", D(0), elasticity, baseline_units=units,
                     baseline_revenue=revenue, baseline_cogs=cogs)  # fmt: skip
    result = project_line(line, no_costs)
    assert (result.units, result.revenue, result.cogs) == (
        units.quantize(D("0.0001")), revenue, cogs,
    )  # fmt: skip


def lines(books: dict[str, Any], scenario: Any) -> dict[str, PriceScenarioLine]:
    with org_context(books["org"]):
        return {line.item.code: line for line in scenario.lines.select_related("item")}


@pytest.mark.django_db
def test_a_scenario_projects_every_line_against_its_baseline() -> None:
    books = scenario_books()
    org = books["org"]
    items = [books[k].pk for k in ("chair", "table", "lamp", "delivery", "set")]
    with org_context(org):
        scenario = create_scenario(
            org, name="October test", item_ids=items, user=books["owner"],
            baseline=(oct_(1), oct_(31)), today=oct_(31),
        )  # fmt: skip
        got = lines(books, scenario)
        assert scenario.price_list == books["retail"] and scenario.currency == "CAD"
        assert got["CH-100"].current_price == D("120") and got["DLV"].current_price == D("50")
        # Set the changes of the October test and project on Nov 1 (rules in force that day).
        changes = {
            "CH-100": ("pct", "-10", "-1.5", "99", None),
            "TB-200": ("amount", "50", "0", "whole", None),
            "LMP-30": ("target_price", "64.99", "-2", "none", None),
            "DLV": ("pct", "10", "0", "none", None),
            "SET-5": ("pct", "-10", "0", "none", "5"),
        }
        for code, (kind, value, elasticity, rounding, expected) in changes.items():
            line = got[code]
            line.change_type, line.change_value = kind, D(value)
            line.elasticity, line.rounding = D(elasticity), rounding
            line.expected_units = D(expected) if expected else None
            line.save()
        project_scenario(scenario, on=oct_(31).replace(month=11, day=1))
        got = lines(books, scenario)
    chair = got["CH-100"]
    assert (chair.baseline_units, chair.baseline_revenue, chair.baseline_cm) == (
        D(14), D("1680.00"), D("662.80"),
    )  # fmt: skip
    assert (chair.projected_price, chair.projected_units) == (D("107.99"), D("16.1018"))
    assert (chair.projected_revenue, chair.projected_cogs) == (D("1738.83"), D("966.11"))
    # 6 % 104.33 + 3 % 52.16 + the chair's packaging 3.00 × 16.1018 = 48.31.
    assert (chair.projected_variable_costs, chair.projected_cm) == (D("204.80"), D("567.92"))
    table = got["TB-200"]
    assert (table.projected_price, table.projected_units, table.projected_revenue) == (
        D("950"), D(2), D("1900.00"),
    )  # fmt: skip
    assert (table.projected_variable_costs, table.projected_cm) == (D("175.00"), D("645.00"))
    lamp = got["LMP-30"]
    assert (lamp.projected_units, lamp.projected_revenue, lamp.projected_cogs) == (
        D("15.5578"), D("1011.10"), D("700.10"),
    )  # fmt: skip
    assert (lamp.projected_variable_costs, lamp.projected_cm) == (D("161.01"), D("149.99"))
    delivery = got["DLV"]
    assert (delivery.projected_price, delivery.projected_cm) == (D("55"), D("50.05"))
    dining_set = got["SET-5"]  # no sales: 5 expected units at the landed cost 900.00
    assert (dining_set.baseline_units, dining_set.unit_cost) == (D(0), D("900"))
    assert (dining_set.projected_units, dining_set.projected_revenue) == (D(5), D("8100.00"))
    assert (dining_set.projected_cogs, dining_set.projected_cm) == (D("4500.00"), D("2871.00"))
    assert {w["code"] for w in dining_set.warnings} == {"manual_units"}
    totals = scenario.totals
    assert totals["baseline"]["cm"] == "1600.05" and totals["projected"]["cm"] == "4283.96"
    assert totals["delta_cm"] == "2683.91" and totals["lines"] == 5
    assert scenario.projected_on == oct_(31).replace(month=11, day=1)


@pytest.mark.django_db
def test_a_scenario_never_changes_a_price() -> None:
    from numo9.items.pricing import resolve_price

    books = scenario_books()
    org = books["org"]
    with org_context(org):
        scenario = create_scenario(
            org, name="Cut", item_ids=[books["chair"].pk], change_value=D("-50"),
            baseline=(oct_(1), oct_(31)), today=oct_(31),
        )  # fmt: skip
        assert lines(books, scenario)["CH-100"].projected_price == D("60.00")
        assert resolve_price(books["chair"], on=oct_(31)).price == D("120")
