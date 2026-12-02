"""I-03-T19 — /api/v1/o/<org>/tax/cca/<tax_year>: get / update claims / post / reopen; feature
tax.cca (402 naming Tax without it); permissions tax.cca.view / tax.cca.claim; tenant sweep."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.assets.models import ClaimStatus, LossCarryForward
from numo9.tenancy.context import org_context
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, ni_500
from .depreciation_helpers import lock
from .purchase_helpers import member

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = org_with_chart()
    ni_500(org)
    full_claim_pools(org)
    owner = member(org, "owner@maple.ca", "owner")
    client = APIClient()
    client.force_authenticate(owner)
    return {"org": org, "api": client, "url": f"/api/v1/o/{org.public_id}/tax/cca/2026"}


def test_get_schedule_with_impact_and_optimal(ctx: dict[str, Any]) -> None:
    body = ctx["api"].get(ctx["url"]).data
    assert body["tax_year"] == 2026 and body["status"] == "draft" and body["editable"]
    assert body["year"]["days"] == 365 and body["year"]["is_short"] is False
    assert [r["class_no"] for r in body["rows"]] == ["8", "10"]
    eight = body["rows"][0]
    assert (eight["rate"], eight["max_cca"], eight["claim"], eight["closing_ucc"]) == (
        "20.00",
        "1000.00",
        "1000.00",
        "9000.00",
    )
    assert body["rows"][1]["opening_source"] == "entered"
    assert body["totals"]["max_cca"] == "1800.00" and body["totals"]["claim"] == "1800.00"
    impact = body["impact"]
    assert (impact["ni_before_cca"], impact["ni_after_cca"], impact["carry_forward"]) == (
        "500.00",
        "-1300.00",
        "1300.00",
    )
    assert impact["loss_effect"] == "creates"
    assert body["optimal"] == {"8": "500.00", "10": "0.00"}
    assert body["carry_forward"] is None


def test_update_post_reopen_round_trip(ctx: dict[str, Any]) -> None:
    api, url = ctx["api"], ctx["url"]
    version = api.get(url).data["version"]
    saved = api.patch(
        url,
        {"version": version, "claims": {"8": "500.00", "10": "0"}, "claim_max_even_if_loss": False},
        format="json",
    )
    assert saved.status_code == 200, saved.data
    assert saved.data["impact"]["ni_after_cca"] == "0.00" and saved.data["version"] == version + 1
    stale = api.patch(url, {"version": version, "claims": {"8": "1000"}}, format="json")
    assert stale.status_code == 409 and stale.data["code"] == "tax.cca.conflict"
    bad = api.patch(url, {"version": version + 1, "claims": {"8": "1,001.00"}}, format="json")
    assert bad.status_code == 400
    assert bad.data["claims"]["8"][0].code == "tax.cca.claim_range"
    full = api.patch(
        url,
        {
            "version": version + 1,
            "claims": {"8": "1,000.00", "10": "800"},
            "claim_max_even_if_loss": True,
        },
        format="json",
    )
    assert full.data["claim_max_even_if_loss"] is True
    posted = api.post(f"{url}/post", format="json")
    assert posted.status_code == 201, posted.data
    assert posted.data["status"] == "posted" and posted.data["journal"]["number"]
    assert posted.data["carry_forward"]["remaining"] == "1300.00"
    assert posted.data["posted_by"]["name"]
    again = api.post(f"{url}/post", format="json")
    assert again.status_code == 409 and again.data["code"] == "tax.cca.already_posted"
    edit = api.patch(url, {"version": posted.data["version"], "claims": {"8": "0"}}, format="json")
    assert edit.status_code == 409 and edit.data["code"] == "tax.cca.posted"
    short = api.post(f"{url}/reopen", {"reason": "no"}, format="json")
    assert short.status_code == 400
    assert short.data["reason"][0].code == "tax.cca.reason_required"
    reopened = api.post(f"{url}/reopen", {"reason": "Client wants UCC kept"}, format="json")
    assert reopened.status_code == 200, reopened.data
    assert reopened.data["status"] == "reopened" and reopened.data["reversal_journal"]
    assert reopened.data["reopen_reason"] == "Client wants UCC kept"
    with org_context(ctx["org"]):
        assert not LossCarryForward.objects.exists()


def test_lock_refusal_names_the_lock(ctx: dict[str, Any]) -> None:
    import datetime as dt

    lock(ctx["org"], dt.date(2026, 12, 31), module="tax")
    refused = ctx["api"].post(f"{ctx['url']}/post", format="json")
    assert refused.status_code == 409 and refused.data["code"] == "tax.cca.locked"
    assert refused.data["detail"].startswith("Sales tax locked to 31 Dec 2026")


def test_unknown_year_is_404_and_next_year_rolls_forward(ctx: dict[str, Any]) -> None:
    base = f"/api/v1/o/{ctx['org'].public_id}/tax/cca"
    assert ctx["api"].get(f"{base}/2030").status_code == 404
    assert ctx["api"].post(f"{base}/2030/post", format="json").status_code == 404
    following = ctx["api"].get(f"{base}/2027")
    assert following.status_code == 200
    assert [(r["class_no"], r["opening_ucc"]) for r in following.data["rows"]] == [
        ("8", "9000.00"),
        ("10", "1866.67"),
    ]


#: org role → (GET, PATCH) statuses.
MATRIX = {
    "owner": (200, 200),
    "admin": (200, 200),
    "accountant_delegate": (200, 200),
    "sales": (403, 403),
    "purchasing": (403, 403),
    "employee": (403, 403),
}


def test_permission_matrix(ctx: dict[str, Any]) -> None:
    from numo9.rbac.system_roles import system_role

    org, url = ctx["org"], ctx["url"]
    for role, (view, claim) in MATRIX.items():
        client = APIClient()
        client.force_authenticate(member(org, f"matrix-{role}@maple.ca", role))
        assert client.get(url).status_code == view, role
        version = ctx["api"].get(url).data["version"]
        patched = client.patch(url, {"version": version, "claims": {}}, format="json")
        assert patched.status_code == claim, role
    for role, may_claim in (("reviewer", False), ("read_only", False), ("accountant", True)):
        keys = system_role("practice", role).permission_keys()
        assert "tax.cca.view" in keys, role
        assert ("tax.cca.claim" in keys) is may_claim, role
    client = APIClient()
    client.force_authenticate(member(org, "staff@maple.ca", "employee"))
    assert client.post(f"{url}/post", format="json").status_code == 403
    assert ctx["api"].get(url).data["status"] == ClaimStatus.DRAFT


def test_without_tax_the_402_names_tax(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("books_only", ["accounting"], "Books only"))
    for response in (
        ctx["api"].get(ctx["url"]),
        ctx["api"].patch(ctx["url"], {"version": 1, "claims": {}}, format="json"),
        ctx["api"].post(f"{ctx['url']}/post", format="json"),
        ctx["api"].post(f"{ctx['url']}/reopen", {"reason": "Long enough reason"}, format="json"),
    ):
        assert response.status_code == 402
        assert response.data["product"] == "tax"


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["api"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in ("", "/post", "/reopen"):
        assert f"/api/v1/o/{{org}}/tax/cca/{{tax_year}}{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.cca_sweep_urls")
    assert len(results) == 3
    assert [r.problems for r in results if not r.ok] == []
