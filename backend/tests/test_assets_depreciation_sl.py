"""I-02-T02: straight-line book amortization — conventions, residual floor, disposal month and
cumulative rounding (``numo9.assets.book``, shared with the I-01 schedule preview).

The fixtures are worked examples of the straight-line rules of the plan (no client template was
supplied: they are the expected answers to the cent, worked by hand from (cost − residual) / life
months × months with the full-month / half-month convention)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.assets.book import (
    BookSettings,
    Period,
    add_months,
    amortized_months,
    stop_month,
    straight_line_charge,
)
from numo9.assets.book import schedule as book_schedule

D = Decimal


def sl(**values: object) -> BookSettings:
    fields: dict[str, object] = {
        "cost": D("10000.00"),
        "residual": D("0.00"),
        "method": "sl",
        "life_months": 84,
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


def fiscal_years(first_year: int, count: int) -> list[Period]:
    return [
        Period(dt.date(y, 1, 1), dt.date(y, 12, 31)) for y in range(first_year, first_year + count)
    ]


# ---- worked examples (to the cent) --------------------------------------------------------------

SL_FIXTURES = [
    # (name, settings, first month, months, expected charges of the first months, total)
    (
        "10,000 over 84 months, full month",
        sl(),
        dt.date(2026, 7, 1),
        84,
        ["119.05", "119.05", "119.04", "119.05", "119.05", "119.05"],
        "10000.00",
    ),
    (
        "5,000 less 500 residual over 36 months",
        sl(cost=D("5000.00"), residual=D("500.00"), life_months=36),
        dt.date(2026, 7, 1),
        40,
        ["125.00", "125.00", "125.00"],
        "4500.00",
    ),
    (
        "half month: in service 20 Jul starts in August",
        sl(
            cost=D("1200.00"),
            life_months=12,
            in_service_date=dt.date(2026, 7, 20),
            convention="half_month",
        ),
        dt.date(2026, 7, 1),
        14,
        ["0.00", "100.00", "100.00"],
        "1200.00",
    ),
    (
        "half month: in service 15 Jul counts July",
        sl(
            cost=D("1200.00"),
            life_months=12,
            in_service_date=dt.date(2026, 7, 15),
            convention="half_month",
        ),
        dt.date(2026, 7, 1),
        13,
        ["100.00", "100.00"],
        "1200.00",
    ),
    (
        "full month: in service 31 Jul counts July",
        sl(cost=D("1000.00"), life_months=3, in_service_date=dt.date(2026, 7, 31)),
        dt.date(2026, 7, 1),
        4,
        ["333.33", "333.34", "333.33", "0.00"],
        "1000.00",
    ),
]


def test_straight_line_fixtures_to_the_cent() -> None:
    for name, settings_, first, count, expected, total in SL_FIXTURES:
        rows = book_schedule(settings_, months(first, count))
        got = [f"{r.charge:.2f}" for r in rows[: len(expected)]]
        assert got == expected, name
        assert sum(r.charge for r in rows) == D(total), name
        assert rows[-1].closing_nbv >= settings_.residual, name


def test_twelve_monthly_runs_equal_the_annual_period() -> None:
    settings_ = sl()
    monthly = book_schedule(settings_, months(dt.date(2026, 7, 1), 18))
    yearly = book_schedule(settings_, fiscal_years(2026, 2))
    # FY 2026 (Jul–Dec: 6 months) and the first half of 2027.
    assert sum(r.charge for r in monthly[:6]) == yearly[0].charge == D("714.29")
    assert sum(r.charge for r in monthly[6:18]) == yearly[1].charge == D("1428.57")


def test_life_ending_inside_a_period_charges_the_remainder() -> None:
    settings_ = sl(cost=D("1000.00"), life_months=7)
    quarters = [
        Period(dt.date(2026, 7, 1), dt.date(2026, 9, 30)),
        Period(dt.date(2026, 10, 1), dt.date(2026, 12, 31)),
        Period(dt.date(2027, 1, 1), dt.date(2027, 3, 31)),
        Period(dt.date(2027, 4, 1), dt.date(2027, 6, 30)),
    ]
    rows = book_schedule(settings_, quarters)
    assert [r.charge for r in rows] == [D("428.57"), D("428.57"), D("142.86"), D("0.00")]


def test_disposal_month_follows_the_convention() -> None:
    disposed = dt.date(2027, 3, 10)
    assert stop_month(disposed) == dt.date(2027, 4, 1)  # full month: March counts
    assert stop_month(disposed, "half_month") == dt.date(2027, 3, 1)  # on/before the 15th
    assert stop_month(dt.date(2027, 3, 16), "half_month") == dt.date(2027, 4, 1)
    assert stop_month(None) is None
    march = Period(dt.date(2027, 3, 1), dt.date(2027, 3, 31))
    full = sl(
        cost=D("1200.00"),
        life_months=12,
        in_service_date=dt.date(2026, 7, 1),
        disposal_date=disposed,
    )
    half = sl(
        cost=D("1200.00"),
        life_months=12,
        in_service_date=dt.date(2026, 7, 1),
        convention="half_month",
        disposal_date=disposed,
    )
    assert amortized_months(full, march) == 1 and amortized_months(half, march) == 0
    full_rows = book_schedule(full, months(dt.date(2026, 7, 1), 12))
    assert sum(r.charge for r in full_rows) == D("900.00")  # Jul…Mar: 9 months
    assert sum(r.charge for r in book_schedule(half, months(dt.date(2026, 7, 1), 12))) == D(
        "800.00"
    )


def test_residual_above_cost_and_fully_amortized_charge_nothing() -> None:
    period = Period(dt.date(2026, 7, 1), dt.date(2026, 7, 31))
    assert straight_line_charge(sl(residual=D("12000.00")), period) == D("0.00")
    assert straight_line_charge(sl(), period, D("10000.00")) == D("0.00")
    assert straight_line_charge(sl(), period, D("10500.00")) == D("0.00")


def test_off_the_path_spreads_what_is_left_prospectively() -> None:
    # A change of life after 12 months posted at 84: 1,428.57 posted, now 48 months in all —
    # the 8,571.43 left over the 36 months left (no catch-up).
    settings_ = sl(life_months=48)
    period = Period(dt.date(2027, 7, 1), dt.date(2027, 7, 31))
    assert straight_line_charge(settings_, period, D("1428.57")) == D("238.10")


# ---- property: never below residual, total exact, any split the same ----------------------------

money = st.integers(min_value=1, max_value=50_000_000).map(lambda c: D(c) / 100)


@st.composite
def straight_line_assets(draw: st.DrawFn) -> BookSettings:
    cost = draw(money)
    residual = draw(st.one_of(st.just(D("0.00")), money))
    disposed = draw(st.one_of(st.none(), st.integers(min_value=0, max_value=150)))
    in_service = draw(st.dates(min_value=dt.date(2020, 1, 1), max_value=dt.date(2030, 12, 31)))
    return BookSettings(
        cost=cost,
        residual=residual,
        method="sl",
        in_service_date=in_service,
        life_months=draw(st.integers(min_value=1, max_value=120)),
        convention=draw(st.sampled_from(["full_month", "half_month"])),
        disposal_date=None if disposed is None else in_service + dt.timedelta(days=disposed * 30),
    )


@settings(max_examples=150, deadline=None)
@given(straight_line_assets())
def test_property_never_below_residual_and_exact_total(asset: BookSettings) -> None:
    assert asset.life_months is not None
    first = asset.in_service_date.replace(day=1)
    rows = book_schedule(asset, months(first, asset.life_months + 3))
    floor = min(asset.residual, asset.cost)
    for row in rows:
        assert row.charge >= 0
        assert row.closing_nbv >= floor
    total = sum((r.charge for r in rows), D("0"))
    assert total <= asset.depreciable
    if asset.disposal_date is None:
        assert total == asset.depreciable


@settings(max_examples=100, deadline=None)
@given(straight_line_assets())
def test_property_monthly_runs_equal_yearly_periods(asset: BookSettings) -> None:
    assert asset.life_months is not None
    year = asset.in_service_date.year
    count = asset.life_months // 12 + 2
    years = fiscal_years(year, count)
    by_year = book_schedule(asset, years)
    monthly = book_schedule(asset, months(dt.date(year, 1, 1), 12 * count))
    for i, row in enumerate(by_year):
        assert sum(r.charge for r in monthly[12 * i : 12 * i + 12]) == row.charge
