"""I-02-T03: declining-balance book amortization — rate, period fraction, first-period convention
and the fiscal-year basis the depreciation runs use (``numo9.assets.book``).

Worked examples of the plan's rule "DB = opening NBV × rate × period fraction" to the cent (no
client DB template was supplied; the client-template fixtures are I-02-T14)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.assets.book import (
    BookSettings,
    Period,
    add_months,
    declining_balance_charge,
    year_of,
)
from numo9.assets.book import schedule as book_schedule

D = Decimal


def db(**values: object) -> BookSettings:
    fields: dict[str, object] = {
        "cost": D("10000.00"),
        "residual": D("0.00"),
        "method": "db",
        "rate": D("20"),
        "in_service_date": dt.date(2026, 7, 1),
        **values,
    }
    return BookSettings(**fields)  # type: ignore[arg-type]


def months(first: dt.date, count: int) -> list[Period]:
    rows = []
    for i in range(count):
        start = add_months(first, i)
        rows.append(Period(start, add_months(start, 1) - dt.timedelta(days=1)))
    return rows


def calendar_years(first: int, count: int) -> list[Period]:
    return [Period(dt.date(y, 1, 1), dt.date(y, 12, 31)) for y in range(first, first + count)]


def april_years(first: int, count: int) -> list[Period]:
    """Fiscal years 1 Apr … 31 Mar."""
    return [Period(dt.date(y, 4, 1), dt.date(y + 1, 3, 31)) for y in range(first, first + count)]


def test_first_period_fraction_and_monthly_runs_on_the_year_opening() -> None:
    # 20 % from 1 Jul 2026: 2026 = 10,000 × 20 % × 6/12 = 1,000.00 (166.67 / 166.66 / 166.67 …),
    # 2027 = 9,000 × 20 % = 1,800.00 (150.00 a month): no compounding inside the year.
    years = calendar_years(2026, 3)
    rows = book_schedule(db(), months(dt.date(2026, 7, 1), 18), years=years)
    assert [f"{r.charge:.2f}" for r in rows[:6]] == [
        "166.67",
        "166.66",
        "166.67",
        "166.67",
        "166.66",
        "166.67",
    ]
    assert sum(r.charge for r in rows[:6]) == D("1000.00")
    assert {r.charge for r in rows[6:18]} == {D("150.00")}
    assert rows[6].year_opening_accumulated == D("1000.00")
    yearly = book_schedule(db(), years)
    assert [r.charge for r in yearly] == [D("1000.00"), D("1800.00"), D("1440.00")]


def test_half_month_first_period_and_residual_floor_on_monthly_runs() -> None:
    settings_ = db(
        residual=D("6000.00"),
        rate=D("30"),
        in_service_date=dt.date(2026, 4, 10),
        convention="half_month",
    )
    rows = book_schedule(settings_, months(dt.date(2026, 1, 1), 36), years=calendar_years(2026, 3))
    assert [r.charge for r in rows[:3]] == [D("0.00")] * 3  # before April
    assert sum(r.charge for r in rows[:12]) == D("2250.00")  # 9 months × 250.00
    # 2027: 30 % of 7,750 = 2,325 a year (193.75 a month), stopped at the residual (1,750 left).
    assert rows[12].charge == D("193.75")
    assert sum(r.charge for r in rows[12:24]) == D("1750.00")
    assert rows[-1].closing_nbv == D("6000.00")
    late = db(in_service_date=dt.date(2026, 7, 16), convention="half_month")
    assert book_schedule(late, calendar_years(2026, 1))[0].charge == D("833.33")  # 5/12


def test_fiscal_year_ending_31_march() -> None:
    years = april_years(2026, 2)
    rows = book_schedule(db(), months(dt.date(2026, 7, 1), 21), years=years)
    # FY 2026-27: Jul…Mar = 9 months → 1,500.00; FY 2027-28: 8,500 × 20 % = 1,700.00.
    assert sum(r.charge for r in rows[:9]) == D("1500.00")
    assert sum(r.charge for r in rows[9:21]) == D("1700.00")


def test_a_later_run_continues_the_year_from_its_opening() -> None:
    years = calendar_years(2026, 2)
    first = book_schedule(db(), months(dt.date(2026, 7, 1), 9), years=years)  # to Mar 2027
    accumulated = first[-1].accumulated
    opening = first[-1].year_opening_accumulated
    rest = book_schedule(
        db(),
        months(dt.date(2027, 4, 1), 9),
        accumulated,
        years=years,
        year_opening_accumulated=opening,
    )
    whole = book_schedule(db(), months(dt.date(2026, 7, 1), 18), years=years)
    assert [r.charge for r in first + rest] == [r.charge for r in whole]


def test_tracked_from_the_register_start_inside_a_year() -> None:
    # In service 2024, 3,600 brought in at a 1 Oct 2026 start date: Oct…Dec = 3 months of 20 % of
    # the 6,400 left: 320.00.
    settings_ = db(in_service_date=dt.date(2024, 1, 1))
    rows = book_schedule(
        settings_, months(dt.date(2026, 10, 1), 3), D("3600.00"), years=calendar_years(2026, 1)
    )
    assert sum(r.charge for r in rows) == D("320.00")


def test_year_of_and_without_a_year_unchanged() -> None:
    years = calendar_years(2026, 2)
    assert year_of(years, Period(dt.date(2027, 3, 1), dt.date(2027, 3, 31))) == years[1]
    with pytest.raises(ValueError):
        year_of(years, Period(dt.date(2025, 3, 1), dt.date(2025, 3, 31)))
    period = Period(dt.date(2026, 7, 1), dt.date(2026, 7, 31))
    assert declining_balance_charge(db(), period) == D("166.67")
    assert declining_balance_charge(db(), period, D("10000.00")) == D("0.00")


money = st.integers(min_value=100, max_value=50_000_000).map(lambda c: D(c) / 100)


@st.composite
def db_assets(draw: st.DrawFn) -> BookSettings:
    cost = draw(money)
    return BookSettings(
        cost=cost,
        residual=draw(st.one_of(st.just(D("0.00")), money)),
        method="db",
        rate=D(draw(st.integers(min_value=1, max_value=10000))) / 100,
        in_service_date=draw(
            st.dates(min_value=dt.date(2020, 1, 1), max_value=dt.date(2030, 12, 31))
        ),
        convention=draw(st.sampled_from(["full_month", "half_month"])),
    )


@settings(max_examples=120, deadline=None)
@given(db_assets())
def test_property_monthly_runs_equal_years_and_never_below_residual(asset: BookSettings) -> None:
    year = asset.in_service_date.year
    years = calendar_years(year, 6)
    by_year = book_schedule(asset, years)
    monthly = book_schedule(asset, months(dt.date(year, 1, 1), 72), years=years)
    floor = min(asset.residual, asset.cost)
    for row in monthly:
        assert row.charge >= 0 and row.closing_nbv >= floor
    for i, row in enumerate(by_year):
        assert sum(r.charge for r in monthly[12 * i : 12 * i + 12]) == row.charge
