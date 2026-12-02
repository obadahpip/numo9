"""I-02-T11: /api/v1/o/<org>/assets/depreciation-runs — preview / post / rollback / settings and
the continuity report; permission assets.depreciate (assets.view to read); the permission matrix,
402 without Accounting, tenant sweep."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.assets.models import DepreciationRun, RunStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe

from .asset_helpers import org_with_chart
from .depreciation_helpers import lock, registered_asset
from .purchase_helpers import member

pytestmark = pytest.mark.django_db
NOV = "2026-11-30"


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = org_with_chart()
    registered_asset(org)
    owner = member(org, "owner@maple.ca", "owner")
    client = APIClient()
    client.force_authenticate(owner)
    base = f"/api/v1/o/{org.public_id}/assets"
    return {"org": org, "api": client, "runs": f"{base}/depreciation-runs", "base": base}


def test_preview_post_list_detail_rollback(ctx: dict[str, Any]) -> None:
    api, runs = ctx["api"], ctx["runs"]
    listed = api.get(runs).data
    assert listed["results"] == [] and listed["last_run"] is None
    assert listed["auto_run"] is False and listed["default_period_end"] is not None
    shown = api.post(f"{runs}/preview", {"period_end": NOV}, format="json")
    assert shown.status_code == 200, shown.data
    body = shown.data
    assert body["total"] == "595.24" and body["asset_count"] == 1
    assert body["by_type"][0]["expense_account"]["code"] == "6500"
    assert body["lines"][0]["months"] == 5 and body["lines"][0]["catch_up"] is True
    assert not DepreciationRun._base_manager.filter(organisation=ctx["org"]).exists()
    posted = api.post(f"{runs}/post", {"period_end": NOV}, format="json")
    assert posted.status_code == 201, posted.data
    run = posted.data
    assert run["status"] == "posted" and run["total"] == "595.24" and run["can_roll_back"]
    assert run["journal"]["number"] and run["posted_by"]["name"]
    again = api.post(f"{runs}/post", {"period_end": NOV}, format="json")
    assert again.status_code == 409
    assert again.data["code"] == "assets.depreciation.already_run"
    detail = api.get(f"{runs}/{run['id']}").data
    assert [line["amount"] for line in detail["lines"]] == ["595.24"]
    listed = api.get(runs).data
    assert [r["id"] for r in listed["results"]] == [run["id"]]
    assert listed["last_run"]["id"] == run["id"]
    short = api.post(f"{runs}/{run['id']}/rollback", {"reason": "no"}, format="json")
    assert short.status_code == 400
    assert short.data["reason"][0].code == "assets.depreciation.reason_required"
    rolled = api.post(
        f"{runs}/{run['id']}/rollback", {"reason": "Wrong life on the desk"}, format="json"
    )
    assert rolled.status_code == 200, rolled.data
    assert rolled.data["status"] == "rolled_back" and rolled.data["reversal_journal"]
    assert rolled.data["rollback_reason"] == "Wrong life on the desk"
    assert api.get(runs).data["last_run"] is None


def test_input_and_state_refusals(ctx: dict[str, Any]) -> None:
    api, runs = ctx["api"], ctx["runs"]
    mid = api.post(f"{runs}/preview", {"period_end": "2026-11-15"}, format="json")
    assert mid.status_code == 400
    assert mid.data["period_end"][0].code == "assets.depreciation.period_end"
    assert api.post(f"{runs}/post", {}, format="json").status_code == 400
    lock(ctx["org"], dt.date(2026, 11, 30))
    locked = api.post(f"{runs}/post", {"period_end": NOV}, format="json")
    assert locked.status_code == 409 and locked.data["code"] == "assets.depreciation.locked"
    assert locked.data["detail"].startswith("GL locked to 30 Nov 2026")
    missing = api.get(f"{runs}/00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404


def test_settings_and_continuity(ctx: dict[str, Any]) -> None:
    api, runs = ctx["api"], ctx["runs"]
    assert api.get(f"{runs}/settings").data == {"auto_run": False}
    changed = api.patch(f"{runs}/settings", {"auto_run": True}, format="json")
    assert changed.data == {"auto_run": True}
    assert api.get(runs).data["auto_run"] is True
    api.post(f"{runs}/post", {"period_end": NOV}, format="json")
    report = api.get(f"{ctx['base']}/continuity", {"from": "2026-01-01", "to": NOV})
    assert report.status_code == 200
    assert report.data["totals"]["charge"] == "595.24"
    assert report.data["totals"]["additions"] == "10000.00"
    assert report.data["rows"][0]["assets"][0]["charge"] == "595.24"
    bad = api.get(f"{ctx['base']}/continuity", {"from": "2026-12-01", "to": "2026-01-31"})
    assert bad.status_code == 400


#: Who may do what (org roles; system role rules over the catalogue, A-03-T03).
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

    org, runs = ctx["org"], ctx["runs"]
    for role, (view, depreciate) in MATRIX.items():
        client = APIClient()
        client.force_authenticate(member(org, f"matrix-{role}@maple.ca", role))
        assert client.get(runs).status_code == view, role
        assert client.get(f"{ctx['base']}/continuity").status_code == view, role
        shown = client.post(f"{runs}/preview", {"period_end": NOV}, format="json")
        assert shown.status_code == depreciate, role
        setting = client.patch(f"{runs}/settings", {"auto_run": False}, format="json")
        assert setting.status_code == depreciate, role
    # Practice roles: reviewers and read-only staff see runs but can't post them.
    for role, keys in (
        ("reviewer", system_role("practice", "reviewer").permission_keys()),
        ("read_only", system_role("practice", "read_only").permission_keys()),
        ("accountant", system_role("practice", "accountant").permission_keys()),
    ):
        assert "assets.view" in keys, role
        assert ("assets.depreciate" in keys) is (role == "accountant"), role
    # Posting needs assets.depreciate too: an employee can't post or roll back.
    client = APIClient()
    client.force_authenticate(member(org, "staff2@maple.ca", "employee"))
    assert client.post(f"{runs}/post", {"period_end": NOV}, format="json").status_code == 403
    with org_context(org):
        assert not DepreciationRun.objects.filter(status=RunStatus.POSTED).exists()


def test_without_accounting_the_402_names_accounting(ctx: dict[str, Any]) -> None:
    package("starter", ["accounting"], "Starter")
    subscribe(ctx["org"], package("tax_only", ["tax"], "Tax only"))
    for response in (
        ctx["api"].get(ctx["runs"]),
        ctx["api"].post(f"{ctx['runs']}/post", {"period_end": NOV}, format="json"),
        ctx["api"].get(f"{ctx['base']}/continuity"),
    ):
        assert response.status_code == 402
        assert response.data["product"] == "accounting"


def test_cross_organisation_run_is_404(ctx: dict[str, Any]) -> None:
    run = ctx["api"].post(f"{ctx['runs']}/post", {"period_end": NOV}, format="json").data
    other = org_with_chart("Another Org Ltd.")
    client = APIClient()
    client.force_authenticate(member(other, "owner@another.ca", "owner"))
    theirs = f"/api/v1/o/{other.public_id}/assets/depreciation-runs/{run['id']}"
    assert client.get(theirs).status_code == 404
    refused = client.post(f"{theirs}/rollback", {"reason": "Not mine at all"}, format="json")
    assert refused.status_code == 404


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["api"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "assets/depreciation-runs",
        "assets/depreciation-runs/preview",
        "assets/depreciation-runs/post",
        "assets/depreciation-runs/settings",
        "assets/depreciation-runs/{public_id}",
        "assets/depreciation-runs/{public_id}/rollback",
        "assets/continuity",
    ):
        assert f"/api/v1/o/{{org}}/{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.depreciation_sweep_urls")
    assert len(results) == 7
    assert [r.problems for r in results if not r.ok] == []
