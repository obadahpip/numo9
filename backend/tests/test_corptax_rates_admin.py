"""G-08-T17 — rates admin: the platform owner adds effective-dated rows (a new rate effective next
year leaves the current computation unchanged) and confirms seeded values; practices propose
overrides from an organisation, the platform owner accepts or rejects them."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.audit.models import AuditEvent
from numo9.corptax.models import CorporateTaxRate, RateProposal
from numo9.corptax.rates import period_rate
from numo9.corptax.versions import compute
from tests.test_platform_lists import staff

from .asset_helpers import org_with_chart
from .corptax_helpers import t2_books
from .purchase_helpers import member

pytestmark = pytest.mark.django_db
D = Decimal
RATES = "/api/v1/platform/tax/corporate-rates"
PROPOSALS = "/api/v1/platform/tax/corporate-rate-proposals"


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    t2_books(books)
    return books


def test_new_rate_next_year_leaves_this_year_unchanged(org: Any) -> None:
    before = compute(org, 2026)
    owner = staff("platform_owner")
    added = owner.post(
        RATES,
        {
            "jurisdiction": "ON",
            "rate_type": "small_business",
            "rate": "2.0",
            "business_limit": "500000.00",
            "effective_from": "2027-01-01",
            "source": "Ontario budget (example)",
        },
        "application/json",
    )
    assert added.status_code == 201, added.content
    assert added.json()["effective_to"] is None
    ended = CorporateTaxRate.objects.get(
        jurisdiction="ON", rate_type="small_business", effective_from=dt.date(2026, 7, 1)
    )
    assert ended.effective_to == dt.date(2026, 12, 31)  # the open row ends the day before
    after = compute(org, 2026)
    assert after.pk == before.pk and after.total_tax == before.total_tax  # unchanged
    assert (
        period_rate("ON", "small_business", dt.date(2027, 1, 1), dt.date(2027, 12, 31)).percent == 2
    )
    assert AuditEvent._base_manager.filter(action="corptax.rate.added").exists()


def test_overlap_and_general_limit_refused_confirm_and_access() -> None:
    owner = staff("platform_owner")
    overlap = owner.post(
        RATES,
        {
            "jurisdiction": "AB",
            "rate_type": "general",
            "rate": "7",
            "effective_from": "2026-06-01",
            "end_previous": False,
        },
        "application/json",
    )
    assert overlap.status_code == 400
    assert "overlaps" in str(overlap.json()["effective_from"][0])
    limit = owner.post(
        RATES,
        {
            "jurisdiction": "AB",
            "rate_type": "general",
            "rate": "7",
            "business_limit": "1",
            "effective_from": "2030-01-01",
        },
        "application/json",
    )
    assert limit.status_code == 400 and "business_limit" in limit.json()
    row = CorporateTaxRate.objects.get(jurisdiction="AB", rate_type="general")
    confirmed = owner.post(f"{RATES}/{row.pk}/confirm")
    assert confirmed.status_code == 200 and confirmed.json()["client_confirmed"] is True
    listing = owner.get(RATES).json()
    assert len(listing["rates"]) == 30 and listing["pending_proposals"] == 0
    support = staff("platform_support")
    assert support.get(RATES).status_code in (403, 404)


def test_practice_proposal_rejected_then_accepted(org: Any) -> None:
    accountant = APIClient()
    accountant.force_authenticate(member(org, "owner@maple.ca", "owner"))
    base = f"/api/v1/o/{org.public_id}/tax/corporate/rates"
    body = {
        "jurisdiction": "QC",
        "rate_type": "small_business",
        "rate": "2.2",
        "business_limit": "500000.00",
        "effective_from": "2026-05-01",
        "note": "Quebec, 4 May 2026: 2.2 % for years beginning after 29 Apr 2026",
    }
    missing = accountant.post(f"{base}/proposals", {**body, "note": ""}, format="json")
    assert missing.status_code == 400 and "note" in missing.data
    proposed = accountant.post(f"{base}/proposals", body, format="json")
    assert proposed.status_code == 201 and proposed.data["status"] == "pending"
    seen = accountant.get(base).data
    assert [p["status"] for p in seen["proposals"]] == ["pending"] and len(seen["rates"]) == 30
    owner = staff("platform_owner")
    pending = owner.get(PROPOSALS).json()["proposals"]
    assert pending[0]["organisation"] == org.name
    url = f"{PROPOSALS}/{pending[0]['id']}/decide"
    assert owner.post(url, {"accept": False}, "application/json").status_code == 400
    rejected = owner.post(url, {"accept": False, "note": "Not enacted"}, "application/json")
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    assert owner.post(url, {"accept": True}, "application/json").status_code == 400  # decided
    second = accountant.post(f"{base}/proposals", body, format="json").data
    accepted = owner.post(
        f"{PROPOSALS}/{second['id']}/decide", {"accept": True}, "application/json"
    )
    assert accepted.status_code == 200, accepted.content
    row = RateProposal._base_manager.get(public_id=second["id"]).rate_row
    assert row is not None and row.rate == D("2.2000")
    assert row.effective_from == dt.date(2026, 5, 1)
    qc = period_rate("QC", "small_business", dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    assert [s.days for s in qc.segments] == [120, 245]
