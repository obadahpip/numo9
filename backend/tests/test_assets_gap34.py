"""I-01-T22 — gap-34 on the API (xero_teardown §5.10: Xero's fixed assets are unusable until a
start date is set; the register isn't tied to the chart). A fresh organisation — chart loaded,
nothing else — opens the register (no setup required, start date derived) and adds and
registers an asset straight away; the asset's type ties it to the chart's accounts and the
register reconciles to the GL. Browser half: frontend/e2e/gap-34.spec.ts (@gap-34)."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from .asset_helpers import org_with_chart
from .purchase_helpers import member

pytestmark = [pytest.mark.django_db, pytest.mark.gap("gap-34")]


def test_gap34_fresh_organisation_adds_an_asset_without_any_setup() -> None:
    org = org_with_chart("Fresh Start Ltd.")
    owner = member(org, "owner@fresh.ca", "owner")
    client = APIClient()
    client.force_authenticate(owner)
    base = f"/api/v1/o/{org.public_id}"

    overview = client.get(f"{base}/assets/overview").json()
    assert overview["setup_required"] is False and overview["empty"] is True
    assert overview["start_source"] == "fiscal_year" and overview["start_date"]

    types = client.get(f"{base}/asset-types").json()["results"]
    furniture = next(t for t in types if t["template_key"] == "furniture")
    assert furniture["cost_account"]["code"] == "1620"  # tied to the chart (gap 34)

    made = client.post(
        f"{base}/assets",
        {
            "name": "Reception desk",
            "asset_type": furniture["id"],
            "cost": "10000.00",
            "purchase_date": "2026-07-01",
            "register": True,
        },
        format="json",
    )
    assert made.status_code == 201, made.json()
    asset = made.json()
    assert asset["status"] == "registered" and asset["cca_class"]["class_no"] == "8"
    schedule = client.get(f"{base}/assets/{asset['id']}/schedule").json()
    assert [r["cca"] for r in schedule["rows"][:2]] == ["1000.00", "1800.00"]
    recon = client.get(f"{base}/assets/reconciliation", {"as_of": "2026-12-31"}).json()
    # Nothing posted to 1620 yet: the register shows the difference instead of hiding it.
    assert recon["register_cost"] == "10000.00" and recon["difference"] == "10000.00"
