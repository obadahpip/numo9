"""I-05-T03 — catch-up amortization to the disposal date with the I-02 calculators: the charge to
the date is what the depreciation runs' schedule charges for the same months."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.disposals import DisposalRefused, catch_up
from numo9.assets.runs import post_run, preview

from .asset_helpers import default_type, org_with_chart
from .depreciation_helpers import db_asset, registered_asset

pytestmark = pytest.mark.django_db
D = Decimal
TODAY = dt.date(2026, 12, 31)


def run_line(org: Any, asset: Any, period_end: dt.date) -> Any:
    """The asset's line in the run preview to ``period_end`` (what a run would charge)."""
    found = [
        line for line in preview(org, period_end, today=TODAY).lines if line.asset_id == asset.pk
    ]
    return found[0] if found else None


def test_before_any_run_the_catch_up_is_the_schedule_to_the_disposal_month() -> None:
    org = org_with_chart()
    desk = registered_asset(org)  # 10,000.00 SL 84 months from 1 Jul 2026, full month
    result = catch_up(org, desk, dt.date(2026, 11, 20))
    expected = run_line(org, desk, dt.date(2026, 11, 30))
    assert result.amount == expected.amount == D("595.24")  # 10,000 × 5 / 84
    assert (result.start, result.end, result.months) == (
        dt.date(2026, 7, 1),
        dt.date(2026, 11, 30),
        5,
    )
    assert result.accumulated_before == D("0.00") and result.accumulated == D("595.24")
    assert result.stop == dt.date(2026, 12, 1) and result.last_run_end is None


def test_after_a_run_the_catch_up_continues_from_it() -> None:
    org = org_with_chart()
    desk = registered_asset(org)
    post_run(org, dt.date(2026, 8, 31), today=TODAY)  # July + August: 238.10
    result = catch_up(org, desk, dt.date(2026, 11, 20))
    expected = run_line(org, desk, dt.date(2026, 11, 30))
    assert result.amount == expected.amount == D("357.14")  # 595.24 − 238.10
    assert result.start == dt.date(2026, 9, 1) and result.months == 3
    assert result.accumulated_before == D("238.10") and result.accumulated == D("595.24")
    assert result.last_run_end == dt.date(2026, 8, 31)


def test_half_month_convention_decides_the_last_month() -> None:
    org = org_with_chart()
    shelf = registered_asset(org, name="Shelving", convention="half_month")
    early = catch_up(org, shelf, dt.date(2026, 11, 10))  # Nov not amortized
    late = catch_up(org, shelf, dt.date(2026, 11, 16))  # Nov amortized
    assert early.amount == run_line(org, shelf, dt.date(2026, 10, 31)).amount
    assert early.months == 4 and early.end == dt.date(2026, 10, 31)
    assert late.amount == run_line(org, shelf, dt.date(2026, 11, 30)).amount
    assert late.months == 5


def test_declining_balance_keeps_the_fiscal_year_basis() -> None:
    org = org_with_chart()
    van = db_asset(org, default_type(org, "vehicles"), in_service_date=dt.date(2026, 8, 1))
    post_run(org, dt.date(2026, 9, 30), today=TODAY)
    result = catch_up(org, van, dt.date(2026, 12, 5))
    # 10,000 × 20 % × 5/12 = 833.33 for Aug–Dec, less Aug–Sep already posted (333.33).
    assert result.amount == run_line(org, van, dt.date(2026, 12, 31)).amount == D("500.00")
    assert result.accumulated == D("833.33")
    assert result.year_opening == D("0.00")


def test_a_fully_amortized_asset_has_no_catch_up_left() -> None:
    org = org_with_chart()
    tool = registered_asset(org, name="Hand tools", cost=D("600.00"), useful_life_months=2)
    post_run(org, dt.date(2026, 9, 30), today=TODAY)  # 600.00 over July and August
    result = catch_up(org, tool, dt.date(2026, 11, 20))
    assert result.amount == D("0.00") and result.months == 0 and result.start is None
    assert result.accumulated == D("600.00")


def test_a_run_past_the_last_month_is_refused_naming_it() -> None:
    org = org_with_chart()
    shelf = registered_asset(org, name="Shelving", convention="half_month")
    desk = registered_asset(org, name="Desk")
    post_run(org, dt.date(2026, 11, 30), today=TODAY)
    with pytest.raises(DisposalRefused) as refused:
        catch_up(org, shelf, dt.date(2026, 11, 10))  # November isn't its month any more
    assert refused.value.code == "assets.disposal.after_run"
    assert "30 Nov 2026" in refused.value.messages[0]
    assert "31 Oct 2026" in refused.value.messages[0]
    # Full month: a disposal in November after the November run needs nothing more.
    assert catch_up(org, desk, dt.date(2026, 11, 20)).amount == D("0.00")
