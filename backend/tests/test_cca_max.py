"""I-03-T09 — maximum CCA: rate × (UCC before CCA + adjustment), pro-rated for a short tax year
(the short-year fixture: 1,000.00 × 184 / 365 = 504.11), straight-line classes (Class 13) over
the term, the cost limit, immediate expensing, never above the UCC."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.cca_compute import compute_pools
from numo9.assets.cca_posting import ensure_claim_set
from numo9.tenancy.context import org_context

from .asset_helpers import default_type, org_with_chart
from .depreciation_helpers import registered_asset

pytestmark = pytest.mark.django_db
D = Decimal


def maxima(org: Any, year: int) -> dict[str, D]:
    return {pool.class_no: pool.max_cca for pool in compute_pools(org, year)}


def test_full_year_and_short_first_year() -> None:
    full = org_with_chart("Full Year Ltd.")
    registered_asset(full, in_service_date=dt.date(2026, 7, 15))
    assert maxima(full, 2026) == {"8": D("1000.00")}  # (10,000 − 5,000) × 20 %
    short = org_with_chart("Short Year Ltd.")
    ensure_claim_set(short, 2026, dt.date(2026, 7, 1))  # incorporated 1 Jul 2026: 184 days
    registered_asset(short, in_service_date=dt.date(2026, 7, 15))
    assert maxima(short, 2026) == {"8": D("504.11")}  # 1,000.00 × 184 / 365
    # The year after: no addition, full rate on the UCC carried (claim 0 → 10,000).
    assert maxima(full, 2027) == {"8": D("2000.00")}


def test_straight_line_class_13_over_the_term() -> None:
    org = org_with_chart()
    leasehold = default_type(org, "leasehold")
    registered_asset(
        org,
        leasehold,
        name="Store fit-out",
        cost=D("50000.00"),
        cca_class_no="13",
        useful_life_months=120,
        in_service_date=dt.date(2026, 3, 1),
    )
    registered_asset(
        org,
        leasehold,
        name="Short lease",
        cost=D("6000.00"),
        cca_class_no="13",
        useful_life_months=30,
        in_service_date=dt.date(2026, 3, 1),
    )
    # 50,000 / 10 years = 5,000 and 6,000 / 5 (the minimum) = 1,200; half in the first year.
    assert maxima(org, 2026) == {"13": D("3100.00")}
    assert maxima(org, 2027) == {"13": D("6200.00")}


def test_cost_limit_immediate_expensing_and_the_ucc_ceiling() -> None:
    org = org_with_chart()
    registered_asset(
        org,
        default_type(org, "vehicles"),
        name="Car",
        cost=D("45000.00"),
        cca_class_no="10.1",
        in_service_date=dt.date(2026, 5, 1),
    )
    assert maxima(org, 2026)["10.1"] == D("5850.00")  # (39,000 − 19,500) × 30 %
    designated = org_with_chart("Designated Ltd.")
    registered_asset(
        designated,
        name="Desk",
        cost=D("10000.00"),
        in_service_date=dt.date(2022, 6, 1),
        immediate_expensing=True,
    )
    assert maxima(designated, 2022) == {"8": D("10000.00")}  # deducted in full
    software = org_with_chart("Software Ltd.")
    registered_asset(
        software,
        default_type(software, "computer"),
        name="App",
        cost=D("900.00"),
        cca_class_no="12",
        in_service_date=dt.date(2026, 2, 1),
    )
    assert maxima(software, 2026) == {"12": D("900.00")}  # 100 %, no half-year: all of the UCC


def test_a_lower_maximum_brings_the_claim_down() -> None:
    org = org_with_chart()
    registered_asset(org)
    (pool,) = compute_pools(org, 2026)
    with org_context(org):
        pool.claim = D("1000.00")
        pool.save()
    registered_asset(org, name="Late", cost=D("100.00"), in_service_date=dt.date(2026, 12, 1))
    from numo9.assets.disposals import DisposalRequest, post_disposal

    desk = registered_asset(
        org, name="Old desk", cost=D("6000.00"), in_service_date=dt.date(2025, 2, 1)
    )
    post_disposal(
        org,
        desk,
        DisposalRequest(dt.date(2026, 10, 1), proceeds=D("6000.00")),
        today=dt.date(2026, 12, 31),
    )
    (after,) = compute_pools(org, 2026)
    # UCC 10,100 − 6,000 = 4,100; half-year −½ × (10,100 − 6,000) = −2,050; 2,050 × 20 % = 410.00.
    assert after.max_cca == D("410.00") and after.claim == D("410.00")
