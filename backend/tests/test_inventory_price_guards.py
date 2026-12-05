"""H-12-T07: guard rails per scenario line — below landed cost, below the minimum margin setting,
units floored, archived item, no baseline, manual units — as warnings with words."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.utils import translation

from numo9.inventory.analytics_models import AnalyticsSettings
from numo9.inventory.price_scenarios import create_scenario, project_scenario
from numo9.inventory.pricing_guards import describe, min_margin
from numo9.tenancy.context import org_context
from tests.pricing_helpers import oct_, scenario_books

pytestmark = pytest.mark.django_db

D = Decimal
NOV1 = oct_(31).replace(month=11, day=1)


def warnings_of(books: dict[str, Any], scenario: Any) -> dict[str, list[str]]:
    with org_context(books["org"]):
        return {
            line.item.code: [w["code"] for w in line.warnings]
            for line in scenario.lines.select_related("item")
        }


def scenario_with(books: dict[str, Any], changes: dict[str, tuple[str, str, str]]) -> Any:
    org = books["org"]
    with org_context(org):
        scenario = create_scenario(
            org, name="Guards", item_ids=[books[k].pk for k in changes],
            baseline=(oct_(1), oct_(31)), today=oct_(31),
        )  # fmt: skip
        for line in scenario.lines.select_related("item"):
            key = next(k for k in changes if books[k].pk == line.item_id)
            kind, value, elasticity = changes[key]
            line.change_type, line.change_value, line.elasticity = kind, D(value), D(elasticity)
            line.save()
        return project_scenario(scenario, on=NOV1)


def test_fixture_lines_carry_their_warnings() -> None:
    books = scenario_books()
    # The set (landed 900.00) at 850 is below cost and loses money; the chair −80 % with −2
    # elasticity has units floored; the lamp target 64.99 stays above its unit cost (none known)
    # but its margin is fine; the table is unchanged.
    scenario = scenario_with(
        books,
        {
            "set": ("target_price", "850", "0"),
            "chair": ("pct", "80", "-2"),
            "lamp": ("target_price", "64.99", "-2"),
            "table": ("pct", "0", "0"),
        },
    )
    got = warnings_of(books, scenario)
    assert got["SET-5"] == ["below_landed_cost", "no_baseline"]
    assert got["CH-100"] == ["units_floored"]
    assert got["LMP-30"] == [] and got["TB-200"] == []
    assert scenario.totals["warnings"] == 3
    with org_context(books["org"]):
        line = scenario.lines.get(item=books["set"])
    landed = next(w for w in line.warnings if w["code"] == "below_landed_cost")
    assert landed == {
        "code": "below_landed_cost", "severity": "warning",
        "params": {"price": "850.00", "cost": "900.00"},
    }  # fmt: skip
    assert describe(landed) == "Below landed cost: 850.00 is under the unit cost 900.00."
    with translation.override("fr-ca"):
        assert "850.00" in describe(landed)


def test_minimum_margin_setting_and_archived_item() -> None:
    books = scenario_books()
    org = books["org"]
    assert min_margin(org) == 0
    with org_context(org):
        AnalyticsSettings(organisation=org, min_margin_pct=D("35")).save()
        chair = books["chair"]
        chair.status = "archived"
        chair.save()
    assert min_margin(org) == D("35")
    # On Nov 1 (3 % payment processing) the chair at −10 % and the unchanged table (CM 554.00
    # of 1,800.00 = 30.8 %) fall under 35 %; the lamp (36.5 %… 35.5 % at 3 %) doesn't.
    scenario = scenario_with(
        books, {"chair": ("pct", "-10", "0"), "table": ("pct", "0", "0"), "lamp": ("pct", "0", "0")}
    )
    got = warnings_of(books, scenario)
    assert got["CH-100"] == ["below_min_margin", "archived_item"]
    assert got["TB-200"] == ["below_min_margin"] and got["LMP-30"] == []
    with org_context(org):
        table = scenario.lines.get(item=books["table"])
    assert table.warnings[0]["params"] == {"margin": "30.8", "minimum": "35.0"}
    assert describe(table.warnings[0]) == (
        "Below the minimum margin: 30.8 % contribution margin, minimum 35.0 %."
    )
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        AnalyticsSettings.objects.filter(organisation=org).update(min_margin_pct=D("100"))


def test_manual_units_and_missing_price_or_cost() -> None:
    books = scenario_books()
    org = books["org"]
    scenario = scenario_with(
        books, {"set": ("pct", "-10", "0"), "delivery": ("target_margin", "40", "0")}
    )
    with org_context(org):
        line = scenario.lines.get(item=books["set"])
        line.expected_units = D("5")
        line.save()
    project_scenario(scenario, on=NOV1)
    got = warnings_of(books, scenario)
    assert got["SET-5"] == ["manual_units"] and got["DLV"] == ["no_cost"]
    with org_context(org):
        line = scenario.lines.get(item=books["set"])
    assert line.warnings[0]["severity"] == "info"
    assert describe(line.warnings[0]) == "Projected from 5 expected units (no baseline sales)."
