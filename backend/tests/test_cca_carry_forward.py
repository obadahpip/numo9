"""I-03-T16 — UCC carry-forward when the claim is below the maximum: the closing UCC is higher by
the unclaimed amount (claim 500 of 1,800 → closing UCC 1,300.00 higher) and the next year opens
there."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.assets.cca_claims import roll_forward, schedule_pools
from numo9.assets.cca_posting import closing_ucc, ensure_claim_set, save_claims
from numo9.assets.models import CCAPool

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, ni_500, pool
from .purchase_helpers import member

pytestmark = pytest.mark.django_db
D = Decimal


def closing(org: Any) -> dict[str, D]:
    return {p.class_no: p.closing_ucc for p in schedule_pools(org, 2026)}


def test_claim_500_leaves_1300_more_ucc_for_next_year() -> None:
    org = org_with_chart()
    ni_500(org)
    full_claim_pools(org)  # computed from the register, claimed in full
    assert closing(org) == {"8": D("9000.00"), "10": D("1866.67")}
    save_claims(
        org, 2026, {"8": D("500.00"), "10": D("0.00")}, version=ensure_claim_set(org, 2026).version
    )
    after = closing(org)
    assert after == {"8": D("9500.00"), "10": D("2666.67")}
    assert sum(after.values(), D(0)) - (D("9000.00") + D("1866.67")) == D("1300.00")
    assert {p.class_no: p.opening_ucc for p in roll_forward(org, 2027)} == after


def test_entered_pools_follow_their_claim_too() -> None:
    org = org_with_chart()
    pool(
        org,
        2026,
        "8",
        opening_ucc="5000.00",
        opening_source="entered",
        max_cca="1000.00",
        closing_ucc="5000.00",
    )
    save_claims(org, 2026, {"8": D("400.00")}, version=ensure_claim_set(org, 2026).version)
    (row,) = list(CCAPool._base_manager.filter(organisation=org, tax_year=2026))
    assert row.entered and row.closing_ucc == D("4600.00")


def test_closing_rule_and_a_closed_class() -> None:
    open_pool = CCAPool(
        opening_ucc=D("3000.00"),
        additions=D("1000.00"),
        dispositions=D("500.00"),
        claim=D("700.00"),
    )
    assert closing_ucc(open_pool) == D("2800.00")  # 3,500 before CCA − 700 claimed
    recaptured = CCAPool(opening_ucc=D("100.00"), dispositions=D("300.00"), recapture=D("200.00"))
    assert closing_ucc(recaptured) == D("0.00")


def test_the_schedule_api_shows_the_higher_closing() -> None:
    org = org_with_chart()
    ni_500(org)
    full_claim_pools(org)
    client = APIClient()
    client.force_authenticate(member(org, "owner@maple.ca", "owner"))
    url = f"/api/v1/o/{org.public_id}/tax/cca/2026"
    opened = client.get(url).data
    saved = client.patch(
        url,
        {"version": opened["version"], "claims": {"8": "500.00", "10": "0.00"}},
        format="json",
    )
    assert saved.status_code == 200, saved.data
    rows = {row["class_no"]: row for row in client.get(url).data["rows"]}
    assert (rows["8"]["closing_ucc"], rows["10"]["closing_ucc"]) == ("9500.00", "2666.67")
    assert (rows["8"]["unclaimed"], rows["10"]["unclaimed"]) == ("500.00", "800.00")
