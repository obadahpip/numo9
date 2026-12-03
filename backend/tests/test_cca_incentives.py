"""I-03-T08 — the Accelerated Investment Incentive factor and immediate expensing as dated data:
the AII fixture (Class 50, 4,000 available for use in 2023) matches its worked example."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.cca_compute import (
    aggregate,
    aii_factor,
    compute_pools,
    immediate_expensing_limit,
    load_incentives,
)

from .asset_helpers import default_type, org_with_chart
from .depreciation_helpers import registered_asset

D = Decimal


def test_the_rules_are_dated_data() -> None:
    data = load_incentives()
    assert {"aii", "immediate_expensing", "source"} <= set(data)
    assert aii_factor(dt.date(2018, 11, 20)) is None  # before the incentive: half-year rule
    assert aii_factor(dt.date(2018, 11, 21)) == D("1.5")
    assert aii_factor(dt.date(2023, 12, 31)) == D("1.5")
    assert aii_factor(dt.date(2024, 1, 1)) == D("1.0")
    assert aii_factor(dt.date(2027, 12, 31)) == D("1.0")
    assert aii_factor(dt.date(2028, 1, 1)) is None  # phased out
    assert immediate_expensing_limit(dt.date(2021, 4, 18)) is None
    assert immediate_expensing_limit(dt.date(2022, 6, 1)) == D("1500000.00")
    assert immediate_expensing_limit(dt.date(2024, 1, 1)) is None


def computer(org: Any, **values: Any) -> Any:
    fields: dict[str, Any] = {
        "name": "Server",
        "cost": D("4000.00"),
        "cca_class_no": "50",
        **values,
    }
    return registered_asset(org, default_type(org, "computer"), **fields)


@pytest.mark.django_db
def test_aii_fixture_class_50_in_2023_adds_half_of_the_net_addition() -> None:
    org = org_with_chart()
    computer(org, in_service_date=dt.date(2023, 5, 1), aii_flag=True)
    fifty = {p.class_no: p for p in compute_pools(org, 2023)}["50"]
    assert (fifty.additions, fifty.adjustments) == (D("4000.00"), D("2000.00"))
    base = fifty.ucc_before_cca + fifty.adjustments
    assert (base * D("0.55")).quantize(D("0.01")) == D("3300.00")  # the worked maximum


@pytest.mark.django_db
def test_factor_one_suspends_the_half_year_rule_and_after_2027_it_returns() -> None:
    org = org_with_chart()
    computer(org, name="2025 server", in_service_date=dt.date(2025, 3, 1), aii_flag=True)
    computer(org, name="2028 server", in_service_date=dt.date(2028, 3, 1), aii_flag=True)
    computer(org, name="No AII", in_service_date=dt.date(2025, 4, 1))
    in_2025 = aggregate(org, 2025)["50"]
    assert in_2025.aii_additions == {D("1.0"): D("4000.00")}
    assert in_2025.half_year_additions == D("4000.00")  # the asset without the flag
    assert in_2025.adjustment == D("-2000.00")  # only the non-AII addition is halved
    assert aggregate(org, 2028)["50"].adjustment == D("-2000.00")  # no AII row: half-year


@pytest.mark.django_db
def test_dispositions_net_half_year_additions_before_aii_additions() -> None:
    from numo9.assets.disposals import DisposalRequest, post_disposal

    org = org_with_chart()
    computer(org, name="AII", in_service_date=dt.date(2023, 5, 1), aii_flag=True)
    computer(org, name="Plain", cost=D("1000.00"), in_service_date=dt.date(2023, 6, 1))
    old = computer(org, name="Old", cost=D("3000.00"), in_service_date=dt.date(2022, 1, 15))
    # Sold in 2023 for 1,500: nets the 1,000 half-year addition, then 500 of the AII addition.
    post_disposal(
        org,
        old,
        DisposalRequest(dt.date(2023, 9, 1), proceeds=D("1500.00")),
        today=dt.date(2026, 12, 31),
    )
    fifty = aggregate(org, 2023)["50"]
    assert fifty.dispositions == D("1500.00")
    assert fifty.adjustment == D("1750.00")  # 0 half-year + ½ × (4,000 − 500)


@pytest.mark.django_db
def test_immediate_expensing_deducts_in_full_up_to_the_limit() -> None:
    org = org_with_chart()
    registered_asset(
        org,
        name="Designated desk",
        cost=D("10000.00"),
        in_service_date=dt.date(2022, 6, 1),
        immediate_expensing=True,
    )
    eight = aggregate(org, 2022)["8"]
    assert (eight.immediate_expensing_additions, eight.immediate_expensing) == (
        D("10000.00"),
        D("10000.00"),
    )
    assert eight.half_year_additions == D("0.00") and eight.adjustment == D("0.00")
    # Above the 1.5 M limit the rest is an ordinary half-year addition.
    other = org_with_chart("Big Spender Ltd.")
    registered_asset(
        other,
        name="Plant",
        cost=D("1600000.00"),
        in_service_date=dt.date(2022, 6, 1),
        immediate_expensing=True,
    )
    big = aggregate(other, 2022)["8"]
    assert big.immediate_expensing == D("1500000.00")
    assert big.half_year_additions == D("100000.00") and big.adjustment == D("-50000.00")
