"""I-03-T07 — half-year rule: the base the rate applies to is reduced by ½ of the net additions
subject to the rule (class flag on, asset flag on): Class 8 10,000 → base 5,000 → 1,000 year 1."""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from numo9.assets.cca_compute import aggregate, compute_pools, half_year_adjustment
from numo9.assets.disposals import DisposalRequest, post_disposal

from .asset_helpers import default_type, org_with_chart
from .depreciation_helpers import registered_asset

D = Decimal


@given(
    subject=st.decimals(min_value=D("0"), max_value=D("1000000"), places=2),
    dispositions=st.decimals(min_value=D("0"), max_value=D("1000000"), places=2),
)
def test_half_of_the_positive_net_additions(subject: D, dispositions: D) -> None:
    adjustment = half_year_adjustment(subject, dispositions)
    assert adjustment <= 0
    half = ((subject - dispositions) / 2).quantize(D("0.01"), rounding=ROUND_HALF_UP)
    assert adjustment == (-half if subject > dispositions else D("0"))


@pytest.mark.django_db
def test_class_8_addition_of_10000_gives_a_1000_first_year_base() -> None:
    org = org_with_chart()
    registered_asset(org)  # Class 8, 10,000.00 in service 1 Jul 2026
    pools = {p.class_no: p for p in compute_pools(org, 2026)}
    eight = pools["8"]
    assert (eight.additions, eight.adjustments) == (D("10000.00"), D("-5000.00"))
    base = eight.ucc_before_cca + eight.adjustments
    assert base == D("5000.00") and (base * D("0.20")).quantize(D("0.01")) == D("1000.00")
    # The next year has no addition: no adjustment.
    assert {p.class_no: p.adjustments for p in compute_pools(org, 2027)}["8"] == D("0.00")


@pytest.mark.django_db
def test_exempt_class_asset_override_and_dispositions_net_the_additions() -> None:
    org = org_with_chart()
    # Class 12 is exempt from the rule (class flag off).
    registered_asset(
        org, default_type(org, "computer"), name="Software", cost=D("900.00"), cca_class_no="12"
    )
    # An asset with its own flag off is left out of the net additions.
    registered_asset(org, name="Exempt desk", cost=D("1000.00"), half_year_rule=False)
    registered_asset(org, name="Shelves", cost=D("4000.00"))
    # A 2025 chair sold in 2026 for 3,000 nets the Class 8 additions subject to the rule.
    chair = registered_asset(
        org, name="Chair", cost=D("3500.00"), in_service_date=dt.date(2025, 2, 1)
    )
    post_disposal(
        org,
        chair,
        DisposalRequest(dt.date(2026, 8, 1), proceeds=D("3000.00")),
        today=dt.date(2026, 12, 31),
    )
    flows = aggregate(org, 2026)
    assert flows["12"].additions == D("900.00") and flows["12"].adjustment == D("0.00")
    eight = flows["8"]
    assert (eight.additions, eight.half_year_additions, eight.dispositions) == (
        D("5000.00"),
        D("4000.00"),
        D("3000.00"),
    )
    assert eight.adjustment == D("-500.00")  # ½ × (4,000 − 3,000)
    pools = {p.class_no: p.adjustments for p in compute_pools(org, 2026)}
    assert pools == {"8": D("-500.00"), "12": D("0.00")}
