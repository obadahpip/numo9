"""H-12-T04: the margin service — SalesItemFact + variable cost rules → GP, GM %, CM, CM %,
per unit; grouped by SKU, category, location and customer. Figures worked by hand from the
October fixture of tests/pricing_helpers.py (CM = revenue − COGS − other variable costs)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.formulas import services as formulas
from numo9.inventory.margins import (
    MarginError,
    MarginQuery,
    MarginResult,
    MarginRow,
    margins,
    waterfall,
)
from numo9.inventory.pricing_formulas import CM_KEY
from tests.pricing_helpers import oct_, october_margins

pytestmark = pytest.mark.django_db

D = Decimal
OCT = (oct_(1), oct_(31))


def by_code(result: MarginResult) -> dict[str | None, MarginRow]:
    return {r.code or r.name or None: r for r in result.rows}


def test_sku_rows_follow_the_rules_in_force_on_each_sale() -> None:
    books = october_margins()
    result = margins(books["org"], MarginQuery(*OCT))
    rows = by_code(result)
    assert [r.code for r in result.rows] == ["TB-200", "CH-100", "LMP-30", "DLV"]  # by revenue
    chair = rows["CH-100"]
    # Oct 5: packaging of Dining (2.00), 2.5 %; Oct 20 / 25: the chair's 3.00, 3 % — credit −1.
    assert (chair.units, chair.revenue, chair.cogs) == (D(14), D("1680.00"), D("840.00"))
    assert chair.costs == {
        "commission": D("100.80"), "payment_processing": D("44.40"), "packaging": D("32.00"),
    }  # fmt: skip
    assert (chair.gross_profit, chair.variable_costs, chair.cm) == (
        D("840.00"), D("177.20"), D("662.80"),
    )  # fmt: skip
    assert (chair.gm_pct, chair.cm_pct) == (D("50.0"), D("39.5"))
    assert (chair.price_per_unit, chair.gp_per_unit, chair.cm_per_unit) == (
        D("120.00"), D("60.00"), D("47.34"),
    )  # fmt: skip
    table = rows["TB-200"]
    assert (table.variable_costs, table.cm, table.cm_pct, table.cm_per_unit) == (
        D("157.00"), D("563.00"), D("31.3"), D("281.50"),
    )  # fmt: skip
    lamp = rows["LMP-30"]
    assert lamp.costs["freight_out"] == D("45.00")
    assert (lamp.variable_costs, lamp.cm, lamp.cm_pct) == (D("121.50"), D("328.50"), D("36.5"))
    delivery = rows["DLV"]
    assert not delivery.costed and chair.costed
    assert (delivery.variable_costs, delivery.cm, delivery.gm_pct) == (
        D("4.25"), D("45.75"), D("100.0"),
    )  # fmt: skip
    # CM = revenue − COGS − other variable costs on every row and the totals.
    for row in [*result.rows, result.totals]:
        assert row.cm == row.revenue - row.cogs - row.variable_costs
    totals = result.totals
    assert (totals.units, totals.revenue, totals.cogs, totals.gross_profit) == (
        D(27), D("4430.00"), D("2370.00"), D("2060.00"),
    )  # fmt: skip
    assert totals.costs == {
        "commission": D("265.80"), "payment_processing": D("113.15"), "packaging": D("36.00"),
        "freight_out": D("45.00"),
    }  # fmt: skip
    assert (totals.variable_costs, totals.cm, totals.cm_pct, totals.gm_pct) == (
        D("459.95"), D("1600.05"), D("36.1"), D("46.5"),
    )  # fmt: skip
    assert set(result.formulas) == {
        "inventory.contribution_margin", "inventory.cm_ratio", "inventory.gross_margin_pct",
    }  # fmt: skip
    assert all(ref["is_default"] for ref in result.formulas.values())


def test_groupings_by_category_location_and_customer_add_up_to_the_same_totals() -> None:
    books = october_margins()
    org = books["org"]
    category = by_code(margins(org, MarginQuery(*OCT, group="category")))
    assert set(category) == {"Chairs", "Dining", "Lighting", None}
    assert category["Chairs"].cm == D("662.80") and category["Dining"].cm == D("563.00")
    location = margins(org, MarginQuery(*OCT, group="location"))
    rows = {r.code or None: r for r in location.rows}
    assert (rows["MAIN"].units, rows["MAIN"].revenue) == (D(11), D("2880.00"))
    assert rows[None].revenue == D("50.00")  # the service has no location
    assert rows["MTL"].variable_costs == D("190.50") and rows["MTL"].cm == D("559.50")
    customer = by_code(margins(org, MarginQuery(*OCT, group="customer")))
    assert customer["Lakeview Hotel"].cm == D("1040.55")
    assert customer["Rideau Interiors"].cm == D("559.50")
    for result in (location, margins(org, MarginQuery(*OCT, group="customer"))):
        assert result.totals.cm == D("1600.05")
        assert sum((r.cm for r in result.rows), D(0)) == D("1600.05")


def test_filters_drill_and_item_selection() -> None:
    books = october_margins()
    org = books["org"]
    dining = margins(org, MarginQuery(*OCT, category_id=books["dining"].pk))
    assert [r.code for r in dining.rows] == ["TB-200", "CH-100"]  # Dining and its Chairs
    assert dining.totals.cm == D("1225.80")
    store = margins(org, MarginQuery(*OCT, location_id=books["store"].pk))
    assert {r.code for r in store.rows} == {"CH-100", "LMP-30"}
    chosen = margins(org, MarginQuery(*OCT, item_ids=(books["lamp"].pk,)))
    assert [r.code for r in chosen.rows] == ["LMP-30"]
    # Before Oct 15 the chair still uses the Dining packaging and 2.5 %.
    early = by_code(margins(org, MarginQuery(oct_(1), oct_(14))))
    assert early["CH-100"].costs == {
        "commission": D("72.00"), "payment_processing": D("30.00"), "packaging": D("20.00"),
    }  # fmt: skip
    empty = margins(org, MarginQuery(dt.date(2025, 1, 1), dt.date(2025, 1, 31)))
    assert empty.rows == [] and empty.totals.cm == 0 and empty.totals.cm_pct is None


def test_waterfall_steps_and_a_client_formula_replaces_the_default() -> None:
    books = october_margins()
    org = books["org"]
    steps = waterfall(margins(org, MarginQuery(*OCT)).totals)
    assert [(s["step"], s["amount"]) for s in steps] == [
        ("revenue", D("4430.00")), ("cogs", D("-2370.00")), ("gross_profit", D("2060.00")),
        ("freight_out", D("-45.00")), ("commission", D("-265.80")),
        ("payment_processing", D("-113.15")), ("packaging", D("-36.00")),
        ("contribution_margin", D("1600.05")),
    ]  # fmt: skip
    # Revenue plus every cost step lands on the contribution margin.
    assert (
        steps[0]["amount"] + sum(s["amount"] for s in steps if s["kind"] == "cost")
        == (steps[-1]["amount"])
    )
    custom = formulas.create_draft(
        key=CM_KEY, organisation=org, name="Client CM", expression="R - C - V - 10",
        inputs=[{"name": n, "label": n, "unit": "CAD", "sample": "1"} for n in "RCV"],
        output_unit="CAD", effective_from=dt.date(2026, 1, 1),
    )  # fmt: skip
    formulas.approve(custom, system=True)
    result = margins(org, MarginQuery(*OCT))
    assert by_code(result)["CH-100"].cm == D("652.80")
    assert result.formulas[CM_KEY]["scope"] == "organisation"


def test_bad_queries_are_refused() -> None:
    with pytest.raises(MarginError) as caught:
        MarginQuery(*OCT, group="supplier")
    assert caught.value.field == "group"
    with pytest.raises(MarginError):
        MarginQuery(oct_(31), oct_(1))
