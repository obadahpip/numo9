"""I-03-T05 — additions and dispositions by class within the tax year, from registered and disposed
assets (disposition = lesser of proceeds and capital cost, I-05), written to the year's pools."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.assets.cca_compute import aggregate, compute_pools
from numo9.assets.cca_posting import post_claims
from numo9.assets.disposals import DisposalRequest, post_disposal, reverse_disposal
from numo9.assets.models import CCAPool, FixedAsset
from numo9.tenancy.context import org_context

from .asset_helpers import default_type, org_with_chart
from .cca_helpers import pool
from .depreciation_helpers import registered_asset
from .purchase_helpers import member

pytestmark = pytest.mark.django_db
D = Decimal
TODAY = dt.date(2026, 12, 31)


def flows(org: Any, year: int) -> dict[str, tuple[D, D]]:
    return {k: (v.additions, v.dispositions) for k, v in aggregate(org, year).items()}


@pytest.fixture
def org() -> Any:
    """2026: desk 10,000 and chairs 2,400 (Class 8), a car 45,000 (Class 10.1, limit 39,000), a
    draft and a deleted asset; 2025: a laptop 2,000 (Class 50) and a truck 8,000 (Class 10), the
    truck sold in 2026 for 7,000 and a shelf sold then reversed."""
    books = org_with_chart()
    vehicles = default_type(books, "vehicles")
    registered_asset(books)
    registered_asset(books, name="Chairs", cost=D("2400.00"), in_service_date=dt.date(2026, 3, 1))
    registered_asset(
        books,
        vehicles,
        name="Car",
        cost=D("45000.00"),
        cca_class_no="10.1",
        in_service_date=dt.date(2026, 5, 1),
    )
    registered_asset(books, name="Draft desk", status="draft")
    gone = registered_asset(books, name="Deleted desk")
    with org_context(books):
        FixedAsset.objects.filter(pk=gone.pk).update(
            deleted_at=dt.datetime(2026, 8, 1, tzinfo=dt.UTC)
        )
    registered_asset(
        books,
        default_type(books, "computer"),
        name="Laptop",
        cost=D("2000.00"),
        cca_class_no="50",
        in_service_date=dt.date(2025, 12, 15),
    )
    truck = registered_asset(
        books,
        vehicles,
        name="Truck",
        cost=D("8000.00"),
        cca_class_no="10",
        in_service_date=dt.date(2025, 3, 1),
    )
    post_disposal(
        books, truck, DisposalRequest(dt.date(2026, 6, 30), proceeds=D("7000.00")), today=TODAY
    )
    shelf = registered_asset(
        books, name="Shelf", cost=D("500.00"), in_service_date=dt.date(2025, 1, 10)
    )
    sold = post_disposal(
        books, shelf, DisposalRequest(dt.date(2026, 4, 1), proceeds=D("100.00")), today=TODAY
    )
    reverse_disposal(sold, reason="Entered on the wrong asset")
    return books


def test_class_totals_of_the_tax_year(org: Any) -> None:
    assert flows(org, 2026) == {
        "8": (D("12400.00"), D("0.00")),
        "10": (D("0.00"), D("7000.00")),  # lesser of 7,000 proceeds and 8,000 capital cost
        "10.1": (D("39000.00"), D("0.00")),  # the prescribed limit, not the 45,000 cost
    }
    assert flows(org, 2025) == {
        "8": (D("500.00"), D("0.00")),  # the shelf (its disposal was reversed)
        "10": (D("8000.00"), D("0.00")),  # the truck was added in 2025, even if since disposed
        "50": (D("2000.00"), D("0.00")),
    }
    assert flows(org, 2024) == {}


def test_compute_writes_the_pools_and_keeps_entered_ones(org: Any) -> None:
    pool(org, 2026, "50", opening_ucc="1100.00", additions="999.00", closing_ucc="2099.00")
    pools = {p.class_no: p for p in compute_pools(org, 2026)}
    assert sorted(pools, key=float) == ["8", "10", "10.1", "50"]
    assert (pools["8"].additions, pools["8"].dispositions) == (D("12400.00"), D("0.00"))
    assert (pools["10"].additions, pools["10"].dispositions) == (D("0.00"), D("7000.00"))
    assert pools["10.1"].additions == D("39000.00") and not pools["10.1"].entered
    assert pools["50"].additions == D("999.00") and pools["50"].entered  # entered: left alone
    # Idempotent.
    again = {p.class_no: p.additions for p in compute_pools(org, 2026)}
    assert again == {k: p.additions for k, p in pools.items()}


def test_rolled_opening_and_disposals_recompute_the_year(org: Any) -> None:
    compute_pools(org, 2025)
    pools = {p.class_no: p for p in compute_pools(org, 2026)}
    # 2025's Class 10 (8,000 added) rolls into 2026; the 7,000 disposition comes out of it.
    assert pools["10"].opening_ucc == D("8000.00") and pools["10"].ucc_before_cca == D("1000.00")
    chairs = FixedAsset._base_manager.get(organisation=org, name="Chairs")
    sale = post_disposal(
        org, chairs, DisposalRequest(dt.date(2026, 9, 1), proceeds=D("500.00")), today=TODAY
    )
    with org_context(org):
        assert CCAPool.objects.get(tax_year=2026, class_no="8").dispositions == D("500.00")
    reverse_disposal(sale, reason="The sale was cancelled")
    with org_context(org):
        assert CCAPool.objects.get(tax_year=2026, class_no="8").dispositions == D("0.00")


def test_a_posted_year_is_not_recomputed(org: Any) -> None:
    from .cca_helpers import journal

    journal(org, [("1010", "5000.00", "0"), ("4000", "0", "5000.00")])
    pools = compute_pools(org, 2026)
    for row in pools:
        row.max_cca = row.claim = D("100.00")
        with org_context(org):
            row.save()
    post_claims(org, 2026)
    registered_asset(org, name="Late desk", cost=D("300.00"), in_service_date=dt.date(2026, 12, 1))
    after = {p.class_no: p.additions for p in compute_pools(org, 2026)}
    assert after["8"] == D("12400.00")  # the posted claim's pools stay as posted


def test_schedule_api_shows_a_year_known_only_from_the_register() -> None:
    books = org_with_chart("Register Only Ltd.")
    registered_asset(books)
    client = APIClient()
    client.force_authenticate(member(books, "owner@register.ca", "owner"))
    shown = client.get(f"/api/v1/o/{books.public_id}/tax/cca/2026")
    assert shown.status_code == 200, shown.data
    row = next(r for r in shown.data["rows"] if r["class_no"] == "8")
    assert row["additions"] == "10000.00"
    assert client.get(f"/api/v1/o/{books.public_id}/tax/cca/2019").status_code == 404
