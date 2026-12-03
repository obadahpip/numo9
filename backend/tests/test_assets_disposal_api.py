"""I-05-T09: /api/v1/o/<org>/assets/<id>/dispose (preview / post), assets/disposals (list,
detail, reverse) and assets/disposal-proceeds; permission assets.dispose (assets.view to read),
the permission matrix, 402 without Accounting, 404 across organisations, tenant sweep."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.assets.models import AssetDisposal
from numo9.tenancy.context import org_context
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe

from .asset_helpers import org_with_chart, posted_journal
from .depreciation_helpers import lock, registered_asset
from .purchase_helpers import member

pytestmark = pytest.mark.django_db
DAY = "2026-11-20"


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = org_with_chart()
    desk = registered_asset(org)
    posted_journal(org, [("1620", "10000.00", "0"), ("1010", "0", "10000.00")])
    owner = member(org, "owner@maple.ca", "owner")
    client = APIClient()
    client.force_authenticate(owner)
    base = f"/api/v1/o/{org.public_id}/assets"
    return {
        "org": org,
        "desk": desk,
        "api": client,
        "base": base,
        "asset": f"{base}/{desk.public_id}",
    }


def test_preview_post_list_detail_reverse(ctx: dict[str, Any]) -> None:
    api, asset, base = ctx["api"], ctx["asset"], ctx["base"]
    body = {"disposal_date": DAY, "kind": "sale", "proceeds": "8000.00"}
    shown = api.post(f"{asset}/dispose/preview", body, format="json")
    assert shown.status_code == 200, shown.data
    preview = shown.data
    assert preview["accounting"]["catch_up"]["amount"] == "595.24"
    assert preview["accounting"]["catch_up"]["months"] == 5
    assert preview["accounting"]["nbv"] == "9404.76"
    assert preview["accounting"]["gain_loss"] == "-1404.76"
    assert preview["accounting"]["result"] == "loss"
    assert preview["tax"] == {
        "tax_year": 2026,
        "class_no": "8",
        "capital_cost": "10000.00",
        "proceeds": "8000.00",
        "disposition": "8000.00",
        "capital_gain": "0.00",
        "has_capital_gain": False,
        "ucc_before": "0.00",
        "ucc_after": "-8000.00",
    }
    journal = preview["journal"]
    assert journal["totals"]["accounting"] == {"debit": "10595.24", "credit": "10595.24"}
    assert journal["totals"]["tax"] == {"debit": "10000.00", "credit": "10000.00"}
    assert [line["account"]["code"] for line in journal["lines"]] == [
        "6500",
        "1621",
        "1621",
        "2320",
        "1620",
        "4510",
        "1790",
    ]
    assert not AssetDisposal._base_manager.filter(organisation=ctx["org"]).exists()
    posted = api.post(f"{asset}/dispose", body, format="json")
    assert posted.status_code == 201, posted.data
    row = posted.data
    # Preview = posted.
    assert row["accounting"]["gain_loss"] == preview["accounting"]["gain_loss"]
    assert row["accounting"]["catch_up"] == preview["accounting"]["catch_up"]["amount"]
    assert row["tax"]["disposition"] == preview["tax"]["disposition"]
    assert row["status"] == "posted" and row["journal"]["number"] and row["can_reverse"]
    assert row["posted_by"]["name"]
    again = api.post(f"{asset}/dispose", body, format="json")
    assert again.status_code == 409 and again.data["code"] == "assets.disposal.not_registered"
    listed = api.get(f"{base}/disposals").data["results"]
    assert [item["id"] for item in listed] == [row["id"]]
    assert api.get(f"{base}/disposals", {"status": "reversed"}).data["results"] == []
    assert api.get(f"{base}/disposals/{row['id']}").data["asset"]["number"] == "FA-0001"
    short = api.post(f"{base}/disposals/{row['id']}/reverse", {"reason": "no"}, format="json")
    assert short.status_code == 400
    assert short.data["reason"][0].code == "assets.disposal.reason_required"
    done = api.post(
        f"{base}/disposals/{row['id']}/reverse", {"reason": "Sale fell through"}, format="json"
    )
    assert done.status_code == 200, done.data
    assert done.data["status"] == "reversed" and done.data["reversal_journal"]["number"]
    assert done.data["can_reverse"] is False


def test_input_and_state_refusals(ctx: dict[str, Any]) -> None:
    api, asset = ctx["api"], ctx["asset"]
    future = api.post(
        f"{asset}/dispose/preview", {"disposal_date": "2099-01-01", "kind": "scrap"}, format="json"
    )
    assert future.status_code == 400
    assert future.data["disposal_date"][0].code == "assets.disposal.date_future"
    bad = api.post(
        f"{asset}/dispose/preview",
        {"disposal_date": DAY, "kind": "sale", "cost_pct": "0"},
        format="json",
    )
    assert bad.status_code == 400 and bad.data["cost_pct"][0].code == "assets.disposal.cost_pct"
    lock(ctx["org"], dt.date(2026, 11, 30))
    locked = api.post(f"{asset}/dispose", {"disposal_date": DAY, "kind": "scrap"}, format="json")
    assert locked.status_code == 409
    assert locked.data["code"] == "assets.disposal.locked"
    assert locked.data["detail"].startswith("GL locked to 30 Nov 2026")


def test_proceeds_picker_lists_open_documents(ctx: dict[str, Any]) -> None:
    from .cca_helpers import journal

    journal(ctx["org"], [("1010", "100.00", "0"), ("2320", "0", "100.00")])  # not a document
    listed = ctx["api"].get(f"{ctx['base']}/disposal-proceeds")
    assert listed.status_code == 200 and listed.data["results"] == []


MATRIX = {
    "owner": (200, 200),
    "admin": (200, 200),
    "accountant_delegate": (200, 200),
    "sales": (403, 403),
    "purchasing": (403, 403),
    "payroll": (403, 403),
    "hr": (403, 403),
    "employee": (403, 403),
}


def test_permission_matrix(ctx: dict[str, Any]) -> None:
    from numo9.rbac.system_roles import system_role

    org, base, asset = ctx["org"], ctx["base"], ctx["asset"]
    for role, (view, dispose) in MATRIX.items():
        client = APIClient()
        client.force_authenticate(member(org, f"matrix-{role}@maple.ca", role))
        assert client.get(f"{base}/disposals").status_code == view, role
        assert client.get(f"{base}/disposal-proceeds").status_code == view, role
        shown = client.post(
            f"{asset}/dispose/preview", {"disposal_date": DAY, "kind": "scrap"}, format="json"
        )
        assert shown.status_code == dispose, role
    for role, keys in (
        ("reviewer", system_role("practice", "reviewer").permission_keys()),
        ("read_only", system_role("practice", "read_only").permission_keys()),
        ("accountant", system_role("practice", "accountant").permission_keys()),
    ):
        assert "assets.view" in keys, role
        assert ("assets.dispose" in keys) is (role == "accountant"), role
    client = APIClient()
    client.force_authenticate(member(org, "staff2@maple.ca", "employee"))
    refused = client.post(f"{asset}/dispose", {"disposal_date": DAY}, format="json")
    assert refused.status_code == 403
    with org_context(org):
        assert not AssetDisposal.objects.exists()


def test_without_accounting_the_402_names_accounting(ctx: dict[str, Any]) -> None:
    package("starter", ["accounting"], "Starter")
    subscribe(ctx["org"], package("tax_only", ["tax"], "Tax only"))
    for response in (
        ctx["api"].get(f"{ctx['base']}/disposals"),
        ctx["api"].post(f"{ctx['asset']}/dispose", {"disposal_date": DAY}, format="json"),
        ctx["api"].post(f"{ctx['asset']}/dispose/preview", {"disposal_date": DAY}, format="json"),
    ):
        assert response.status_code == 402
        assert response.data["product"] == "accounting"


def test_cross_organisation_ids_are_404(ctx: dict[str, Any]) -> None:
    row = (
        ctx["api"]
        .post(f"{ctx['asset']}/dispose", {"disposal_date": DAY, "kind": "scrap"}, format="json")
        .data
    )
    other = org_with_chart("Another Org Ltd.")
    client = APIClient()
    client.force_authenticate(member(other, "owner@another.ca", "owner"))
    theirs = f"/api/v1/o/{other.public_id}/assets"
    assert client.get(f"{theirs}/disposals/{row['id']}").status_code == 404
    reverse = client.post(
        f"{theirs}/disposals/{row['id']}/reverse", {"reason": "Not mine at all"}, format="json"
    )
    assert reverse.status_code == 404
    dispose = client.post(
        f"{theirs}/{ctx['desk'].public_id}/dispose/preview", {"disposal_date": DAY}, format="json"
    )
    assert dispose.status_code == 404


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["api"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "assets/{public_id}/dispose",
        "assets/{public_id}/dispose/preview",
        "assets/disposals",
        "assets/disposals/{public_id}",
        "assets/disposals/{public_id}/reverse",
        "assets/disposal-proceeds",
    ):
        assert f"/api/v1/o/{{org}}/{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.disposal_sweep_urls")
    assert len(results) == 6
    assert [r.problems for r in results if not r.ok] == []
