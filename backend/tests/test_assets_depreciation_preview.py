"""I-02-T05: the run preview — every registered asset's charge to the period end, catch-up
months included; the total is the sum of the per-asset schedules."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.book import BookSettings, Period, add_months
from numo9.assets.book import schedule as book_schedule
from numo9.assets.runs import (
    DepreciationRefused,
    check_period,
    last_month_end,
    month_end,
    preview,
)

from .asset_helpers import default_type, fixed_asset, org_with_chart
from .depreciation_helpers import db_asset, recorded_run, registered_asset

pytestmark = pytest.mark.django_db
D = Decimal
NOV = dt.date(2026, 11, 30)
TODAY = dt.date(2026, 12, 2)


@pytest.fixture
def org() -> Any:
    return org_with_chart()


def months(first: dt.date, last: dt.date) -> list[Period]:
    rows = []
    start = first
    while start <= last:
        nxt = add_months(start, 1)
        rows.append(Period(start, nxt - dt.timedelta(days=1)))
        start = nxt
    return rows


def calendar_years(first: int, last: int) -> list[Period]:
    return [Period(dt.date(y, 1, 1), dt.date(y, 12, 31)) for y in range(first, last + 1)]


def test_preview_totals_equal_the_per_asset_schedules(org: Any) -> None:
    desk = registered_asset(org)  # SL 10,000 / 84 from 1 Jul 2026
    van = db_asset(org, default_type(org, "vehicles"), in_service_date=dt.date(2026, 8, 1))
    fixed_asset(org, name="Draft chair")  # drafts are never charged
    result = preview(org, NOV, today=TODAY)
    by_number = {line.number: line for line in result.lines}
    assert set(by_number) == {desk.number, van.number}
    # Independently: each asset's monthly schedule from its first month to 30 Nov.
    expected = {}
    for asset in (desk, van):
        rows = book_schedule(
            BookSettings.of(asset),
            months(asset.in_service_date, NOV),
            years=calendar_years(2026, 2026),
        )
        expected[asset.number] = sum(r.charge for r in rows)
    assert by_number[desk.number].amount == expected[desk.number] == D("595.24")  # straight(5)
    assert by_number[van.number].amount == expected[van.number] == D("666.67")  # 4/12 of 2,000
    assert result.total == sum(expected.values()) == D("1261.91")
    line = by_number[desk.number]
    assert (line.period_start, line.period_end, line.months) == (dt.date(2026, 7, 1), NOV, 5)
    assert (line.opening_accumulated, line.closing_accumulated, line.closing_nbv) == (
        D("0.00"),
        D("595.24"),
        D("9404.76"),
    )
    # Grouped by asset type with the journal's accounts.
    totals = {t.name: t for t in result.by_type}
    assert totals["Furniture and fixtures"].amount == D("595.24")
    assert totals["Furniture and fixtures"].expense_account.code == "6500"
    assert totals["Furniture and fixtures"].accum_account.code == "1621"
    assert totals["Vehicles"].accum_account.code == "1641"
    assert sum(t.amount for t in result.by_type) == result.total
    assert result.period_start == dt.date(2026, 7, 1) and result.last_run is None


def test_next_run_continues_and_catches_up_assets_registered_late(org: Any) -> None:
    desk = registered_asset(org)
    van = db_asset(org, default_type(org, "vehicles"), in_service_date=dt.date(2026, 8, 1))
    first = preview(org, dt.date(2026, 10, 31), today=TODAY)
    recorded_run(org, dt.date(2026, 10, 31), first)
    shelf = registered_asset(
        org,
        name="Shelving",
        cost=D("1200.00"),
        useful_life_months=12,
        in_service_date=dt.date(2026, 9, 10),
    )
    result = preview(org, NOV, today=TODAY)
    lines = {line.number: line for line in result.lines}
    # The desk continues on its straight-line path: straight(5) − straight(4).
    assert lines[desk.number].amount == D("595.24") - D("476.19")
    assert lines[desk.number].months == 1 and not lines[desk.number].catch_up
    # The van continues the 2026 year on its opening value: 2,000 × 4/12 − 3/12.
    assert lines[van.number].amount == D("666.67") - D("500.00")
    # Shelving in service in September: Sep, Oct, Nov caught up in the November run.
    assert lines[shelf.number].catch_up and lines[shelf.number].months == 3
    assert lines[shelf.number].period_start == dt.date(2026, 9, 1)
    assert lines[shelf.number].amount == D("300.00")
    assert result.catch_up_count == 1 and result.last_run is not None
    # Two runs = one run straight to November.
    earlier = {line.number: line.amount for line in first.lines}
    assert earlier[desk.number] + lines[desk.number].amount == D("595.24")
    assert earlier[van.number] + lines[van.number].amount == D("666.67")


def test_asset_bought_before_the_register_start_starts_from_its_opening(org: Any) -> None:
    from numo9.assets.start import register_start

    start = register_start(org).date
    old = registered_asset(
        org,
        name="Forklift",
        purchase_date=dt.date(2023, 12, 15),
        in_service_date=dt.date(2024, 1, 1),
        useful_life_months=60,
        opening_accum_dep=D("3000.00"),
    )
    period_end = month_end(start)
    lines = preview(org, period_end, today=TODAY).lines
    line = next(row for row in lines if row.number == old.number)
    assert line.opening_accumulated == D("3000.00")
    assert line.months == 1 and not line.catch_up
    # 7,000 left over the months of life left at the start date (no catch-up of earlier months).
    left = 60 - ((start.year - 2024) * 12 + start.month - 1)
    assert line.amount == (D("7000.00") / left).quantize(D("0.01"))


def test_nothing_to_charge_gives_no_line(org: Any) -> None:
    registered_asset(org, name="Not yet", in_service_date=dt.date(2026, 12, 1))
    registered_asset(
        org,
        name="Done",
        cost=D("100.00"),
        useful_life_months=1,
        in_service_date=dt.date(2026, 1, 1),
    )
    result = preview(org, dt.date(2026, 3, 31), today=TODAY)
    assert [line.name for line in result.lines] == ["Done"]
    first = recorded_run(org, dt.date(2026, 3, 31), result)
    assert first is not None
    assert preview(org, dt.date(2026, 4, 30), today=TODAY).lines == ()


def test_period_checks(org: Any) -> None:
    with pytest.raises(DepreciationRefused) as wrong:
        check_period(org, dt.date(2026, 11, 15), TODAY)
    assert wrong.value.code == "assets.depreciation.period_end"
    assert "30 Nov 2026" in wrong.value.messages[0]
    with pytest.raises(DepreciationRefused) as future:
        check_period(org, dt.date(2027, 1, 31), TODAY)
    assert future.value.code == "assets.depreciation.future"
    check_period(org, dt.date(2026, 12, 31), TODAY)  # the current month is allowed
    registered_asset(org)
    recorded_run(org, NOV, preview(org, NOV, today=TODAY))
    with pytest.raises(DepreciationRefused) as again:
        check_period(org, NOV, TODAY)
    assert again.value.code == "assets.depreciation.already_run"
    assert "30 Nov 2026" in again.value.messages[0]
    with pytest.raises(DepreciationRefused) as earlier:
        check_period(org, dt.date(2026, 10, 31), TODAY)
    assert earlier.value.code == "assets.depreciation.before_last_run"
    assert last_month_end(TODAY) == NOV
