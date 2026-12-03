"""I-03-T10 — recapture and terminal loss at the year end: negative UCC → recapture (no CCA,
closing 0); a class emptied with UCC left → terminal loss (no CCA, closing 0)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.cca_claims import enter_opening, roll_forward
from numo9.assets.cca_compute import compute_pools
from numo9.assets.disposals import DisposalRequest, post_disposal, reverse_disposal

from .asset_helpers import default_type, org_with_chart
from .depreciation_helpers import registered_asset

pytestmark = pytest.mark.django_db
D = Decimal
TODAY = dt.date(2026, 12, 31)


def sell(org: Any, asset: Any, proceeds: str, day: dt.date = dt.date(2026, 6, 30)) -> Any:
    return post_disposal(org, asset, DisposalRequest(day, proceeds=D(proceeds)), today=TODAY)


def row(org: Any, year: int, class_no: str) -> Any:
    return {p.class_no: p for p in compute_pools(org, year)}[class_no]


def test_negative_ucc_is_recapture() -> None:
    """The recapture fixture: Class 10 opening 5,000, disposition 7,000 (lesser of 7,000 and the
    8,000 capital cost), another vehicle still held."""
    org = org_with_chart()
    vehicles = default_type(org, "vehicles")
    enter_opening(org, 2026, "10", D("5000.00"))
    truck = registered_asset(
        org,
        vehicles,
        name="Truck",
        cost=D("8000.00"),
        cca_class_no="10",
        in_service_date=dt.date(2025, 3, 1),
    )
    registered_asset(
        org,
        vehicles,
        name="Van",
        cost=D("3000.00"),
        cca_class_no="10",
        in_service_date=dt.date(2024, 3, 1),
    )
    sale = sell(org, truck, "7000.00")
    ten = row(org, 2026, "10")
    assert ten.ucc_before_cca == D("-2000.00")
    assert (ten.recapture, ten.terminal_loss) == (D("2000.00"), D("0.00"))
    assert (ten.max_cca, ten.claim, ten.closing_ucc) == (D("0.00"), D("0.00"), D("0.00"))
    assert {p.class_no for p in roll_forward(org, 2027)} == set()  # nothing carried
    # Undo the sale: no recapture, the class claims again.
    reverse_disposal(sale, reason="Sold the wrong truck")
    ten = row(org, 2026, "10")
    assert (ten.recapture, ten.max_cca) == (D("0.00"), D("1500.00"))  # 5,000 × 30 %
    assert ten.closing_ucc == D("5000.00")


def test_last_property_out_with_ucc_left_is_a_terminal_loss() -> None:
    """The terminal-loss fixture: Class 50 opening 1,200, the last computer sold for 300."""
    org = org_with_chart()
    computers = default_type(org, "computer")
    enter_opening(org, 2026, "50", D("1200.00"))
    laptop = registered_asset(
        org,
        computers,
        name="Laptop",
        cost=D("2000.00"),
        cca_class_no="50",
        in_service_date=dt.date(2025, 5, 1),
    )
    sell(org, laptop, "300.00")
    fifty = row(org, 2026, "50")
    assert fifty.ucc_before_cca == D("900.00")
    assert (fifty.recapture, fifty.terminal_loss) == (D("0.00"), D("900.00"))
    assert (fifty.max_cca, fifty.claim, fifty.closing_ucc) == (D("0.00"), D("0.00"), D("0.00"))


def test_property_left_or_only_an_entered_opening_is_not_a_terminal_loss() -> None:
    org = org_with_chart()
    computers = default_type(org, "computer")
    enter_opening(org, 2026, "50", D("1200.00"))
    laptop = registered_asset(
        org,
        computers,
        name="Laptop",
        cost=D("2000.00"),
        cca_class_no="50",
        in_service_date=dt.date(2025, 5, 1),
    )
    registered_asset(
        org,
        computers,
        name="Desktop",
        cost=D("1500.00"),
        cca_class_no="50",
        in_service_date=dt.date(2025, 6, 1),
    )
    sell(org, laptop, "300.00")
    fifty = row(org, 2026, "50")
    assert fifty.terminal_loss == D("0.00") and fifty.max_cca == D("495.00")  # 900 × 55 %
    # A class known only from its entered opening is never taken as empty.
    enter_opening(org, 2026, "8", D("700.00"))
    eight = row(org, 2026, "8")
    assert eight.terminal_loss == D("0.00") and eight.max_cca == D("140.00")
    # A part disposed of leaves the property in the class.
    other = org_with_chart("Part Sold Ltd.")
    enter_opening(other, 2026, "50", D("1200.00"))
    server = registered_asset(
        other,
        default_type(other, "computer"),
        name="Server",
        cost=D("2000.00"),
        cca_class_no="50",
        in_service_date=dt.date(2025, 5, 1),
    )
    post_disposal(
        other,
        server,
        DisposalRequest(dt.date(2026, 6, 30), proceeds=D("300.00"), cost_pct=D("50")),
        today=TODAY,
    )
    assert row(other, 2026, "50").terminal_loss == D("0.00")
