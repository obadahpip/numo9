"""H-13-T03 — the KPI data-source catalogue: each source returns the fixture's values.

The October books (``tests.kpi_helpers``): P&L revenue 1,000.00 and cost of sales 85.00 (13 chairs
and 4 lamps issued at 5.00); sales facts 16 tracked units, 320.00 revenue, 80.00 COGS; daily stock
values Σ 1,295.00 over 31 days; closing value 80.00; 12 chairs on hand on Sep 30; 21 units received;
the chair at Main out of stock 6 of 31 days, the lamp at the store stocked its 16 days."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.kpis.sources import (
    SOURCES,
    UNMAPPED,
    KpiDataSource,
    SourceContext,
    SourceError,
    SourceValue,
    get_source,
    register_source,
)
from tests.kpi_helpers import OCT, kpi_books, map_cost

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    return kpi_books()


def ctx(books: dict[str, Any], start: dt.date = OCT[0], end: dt.date = OCT[1]) -> SourceContext:
    return SourceContext(books["org"], start, end)


def test_catalogue_is_complete_and_fixed() -> None:
    assert set(SOURCES) >= {
        "revenue", "cogs", "item_revenue", "item_cogs", "units_sold", "avg_inventory_value",
        "on_hand_value", "opening_units", "units_received", "stockout_days", "stock_days", "days",
        "fixed_costs", "variable_costs",
    }  # fmt: skip
    for source in SOURCES.values():
        assert source.unit in ("CAD", "units", "days", "item-days", "ratio"), source.code
        assert str(source.label) and str(source.description)
    with pytest.raises(SourceError):
        get_source("select 1")


def test_ledger_facts_and_snapshot_sources(books: dict[str, Any]) -> None:
    period = ctx(books)
    # The inventory group's sources (H-13); other groups (FN-05 finance) register their own.
    expected = {
        "revenue": D("1000.00"),
        "cogs": D("85.00"),
        "item_revenue": D("320.00"),
        "item_cogs": D("80.00"),
        "units_sold": D("16"),
        "avg_inventory_value": D("1295.00") / 31,
        "on_hand_value": D("80.00"),
        "opening_units": D("12"),
        "units_received": D("21"),
        "stockout_days": D("6"),
        "stock_days": D("47"),
        "days": D("31"),
        "variable_costs": D("85.00"),  # nothing mapped: cost of sales alone
    }
    assert {code: period.value(code).value for code in expected} == expected
    link = str(get_source("revenue").link(period))
    assert link.endswith("date_from=2026-10-01&date_to=2026-10-31")


def test_a_period_without_data(books: dict[str, Any]) -> None:
    period = ctx(books, dt.date(2026, 1, 1), dt.date(2026, 1, 31))
    for code in ("revenue", "cogs", "units_sold", "avg_inventory_value", "stock_days"):
        assert period.value(code).value == 0, code


def test_fixed_costs_need_a_mapping(books: dict[str, Any]) -> None:
    unmapped = ctx(books).value("fixed_costs")
    assert unmapped.value is None and unmapped.reason == UNMAPPED
    assert unmapped.action == "map_costs" and unmapped.message
    map_cost(books, "fixed", account="premises")  # the parent: its child Rent — Main counts
    map_cost(books, "fixed", subtype="amortisation")  # an account group
    assert ctx(books).value("fixed_costs").value == D("350.00")


def test_variable_costs_add_mapped_accounts_without_double_counting(books: dict[str, Any]) -> None:
    map_cost(books, "variable", account="freight")
    map_cost(books, "variable", account="cogs")  # already in cost of sales
    assert ctx(books).value("variable_costs").value == D("125.00")


def test_a_new_source_registers_once() -> None:
    source = KpiDataSource("tests_one", "One", "Always one.", "units", lambda c: SourceValue(D(1)))
    try:
        register_source(source)
        register_source(source)  # idempotent
        with pytest.raises(SourceError):
            register_source(KpiDataSource("tests_one", "Other", "", "units", source.resolver))
    finally:
        SOURCES.pop("tests_one", None)
