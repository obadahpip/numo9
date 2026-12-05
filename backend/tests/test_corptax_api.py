"""G-08-T14 — /api/v1/o/<org>/tax/corporate/<tax_year>: compute / confirm / versions / diff /
preview / payments / profile; feature tax.corporate (402 naming Tax without it); permissions
tax.corporate.view / .prepare / .confirm; OpenAPI contract; tenant sweep."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.ledger.models import JournalEntry
from numo9.tenancy.context import org_context
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe

from .asset_helpers import org_with_chart
from .corptax_helpers import journal, t2_books
from .purchase_helpers import member

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = org_with_chart()
    t2_books(org)
    owner = member(org, "owner@maple.ca", "owner")
    client = APIClient()
    client.force_authenticate(owner)
    base = f"/api/v1/o/{org.public_id}/tax/corporate"
    return {"org": org, "api": client, "url": f"{base}/2026", "base": base}


def test_compute_confirm_round_trip(ctx: dict[str, Any]) -> None:
    api, url = ctx["api"], ctx["url"]
    empty = api.get(url)
    assert empty.status_code == 200 and empty.data["computed"] is False
    computed = api.post(f"{url}/compute", {}, format="json")
    assert computed.status_code == 200, computed.data
    body = computed.data
    assert body["label"] == "estimate" and body["stale"] is False
    version = body["version"]
    assert version["number"] == 1 and version["status"] == "draft"
    assert version["totals"]["net_income_for_tax"] == "178500.00"
    assert version["totals"]["total_tax"] == "20877.16"
    assert version["steps"]["federal"]["total"] == "16065.00"
    assert body["provision_preview"]["amount"] == "20877.16"
    assert body["changes_since_confirmed"]["from"] is None
    refused = api.post(f"{url}/confirm", {"version": 1}, format="json")
    assert refused.status_code == 400
    assert refused.data["attested"][0].code == "tax.corporate.attestation_required"
    done = api.post(f"{url}/confirm", {"version": 1, "attested": True}, format="json")
    assert done.status_code == 201, done.data
    assert done.data["label"] == "confirmed" and done.data["version"]["status"] == "confirmed"
    assert done.data["version"]["confirmed_by"] == {"name": "Owner"}
    assert done.data["provision_preview"] is None
    again = api.post(f"{url}/confirm", {"version": 1, "attested": True}, format="json")
    assert again.status_code == 409 and again.data["code"] == "tax.corporate.already_confirmed"
    journal(ctx["org"], [("1010", "1000.00", "0", "both"), ("4000", "0", "1000.00", "both")])
    stale = api.get(url).data
    assert stale["stale"] is True and stale["stale_reasons"] == ["ledger"]
    assert stale["label"] == "estimate"
    api.post(f"{url}/compute", {}, format="json")
    versions = api.get(f"{url}/versions").data["versions"]
    assert [(v["number"], v["status"]) for v in versions] == [(2, "draft"), (1, "confirmed")]
    changes = api.get(f"{url}/diff").data
    assert (changes["from"], changes["to"]) == (1, 2)
    assert "federal.total" in {row["key"] for row in changes["changes"]}
    assert api.get(f"{url}/preview").data["amount"] == "116.96"
    assert api.get(f"{url}/versions/1").data["steps"]["income"]["net_income_for_tax"] == "178500.00"
    assert api.get(f"{url}/versions/9").status_code == 404


def test_input_errors_and_conflicts(ctx: dict[str, Any]) -> None:
    api, url = ctx["api"], ctx["url"]
    bad = api.post(f"{url}/compute", {"loss_to_apply": "10.00"}, format="json")
    assert bad.status_code == 400
    assert bad.data["loss_to_apply"][0].code == "tax.corporate.loss_too_much"
    assert api.post(f"{url}/compute", {"loss_to_apply": "abc"}, format="json").status_code == 400
    org = ctx["org"]
    with org_context(org):
        from numo9.orgsettings.service import get_settings

        settings = get_settings(org)
        settings.fye_month, settings.fye_day = 3, 31
        settings.save()
    import datetime as dt

    journal(
        org,
        [("1010", "10.00", "0", "both"), ("4000", "0", "10.00", "both")],
        date=dt.date(2026, 1, 15),
    )
    missing = api.post(f"{ctx['base']}/2026/compute", {}, format="json")
    assert missing.status_code == 409 and missing.data["code"] == "tax.corporate.rate_missing"
    assert api.get(f"{ctx['base']}/1999").status_code == 404  # nothing in that year


def test_payments_and_profile(ctx: dict[str, Any]) -> None:
    api, url, base = ctx["api"], ctx["url"], ctx["base"]
    added = api.post(
        f"{url}/payments", {"paid_on": "2026-03-31", "amount": "4,500.00", "reference": "Q1"}
    )
    assert added.status_code == 201 and added.data["amount"] == "4500.00"
    assert api.get(f"{url}/payments").data["total"] == "4500.00"
    zero = api.post(f"{url}/payments", {"paid_on": "2026-03-31", "amount": "0"})
    assert zero.status_code == 400
    assert api.delete(f"{url}/payments/{added.data['id']}").status_code == 204
    assert api.get(f"{url}/payments").data["payments"] == []
    profile = api.get(f"{base}/profile").data
    assert profile["saved"] is False and profile["allocations"] == [
        {"province": "ON", "percent": "100.00"}
    ]
    assert profile["default_expense_account"]["code"] == "7000"
    wrong = api.put(
        f"{base}/profile",
        {"allocations": [{"province": "ON", "percent": "70"}, {"province": "QC", "percent": "20"}]},
        format="json",
    )
    assert wrong.status_code == 400 and "90.00" in str(wrong.data["allocations"][0])
    saved = api.put(
        f"{base}/profile",
        {
            "ccpc": True,
            "business_limit_share": "100",
            "allocations": [
                {"province": "on", "percent": "70"},
                {"province": "QC", "percent": "30"},
            ],
        },
        format="json",
    )
    assert saved.status_code == 200, saved.data
    assert [a["province"] for a in saved.data["allocations"]] == ["ON", "QC"]


def test_permissions(ctx: dict[str, Any]) -> None:
    from numo9.rbac.system_roles import system_role

    for role, may_confirm in (("owner", True), ("accountant_delegate", True), ("sales", False)):
        keys = system_role("organisation", role).permission_keys()
        assert ("tax.corporate.confirm" in keys) is may_confirm, role
    reviewer = system_role("practice", "reviewer").permission_keys()
    assert "tax.corporate.view" in reviewer and "tax.corporate.confirm" not in reviewer
    client = APIClient()
    client.force_authenticate(member(ctx["org"], "staff@maple.ca", "employee"))
    assert client.post(f"{ctx['url']}/compute", {}, format="json").status_code == 403
    assert client.get(ctx["url"]).status_code == 403


def test_without_tax_the_402_names_tax(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("books_only", ["accounting"], "Books only"))
    for response in (
        ctx["api"].get(ctx["url"]),
        ctx["api"].post(f"{ctx['url']}/compute", {}, format="json"),
        ctx["api"].post(f"{ctx['url']}/confirm", {"version": 1, "attested": True}, format="json"),
        ctx["api"].get(f"{ctx['base']}/profile"),
    ):
        assert response.status_code == 402
        assert response.data["product"] == "tax"


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["api"].get("/api/schema/", {"format": "json"}).json()["paths"]
    base = "/api/v1/o/{org}/tax/corporate"
    assert f"{base}/profile" in paths
    for route in (
        "",
        "/compute",
        "/confirm",
        "/versions",
        "/versions/{number}",
        "/diff",
        "/preview",
        "/payments",
        "/payments/{public_id}",
    ):
        assert f"{base}/{{tax_year}}{route}" in paths, route


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.corptax_sweep_urls")
    assert len(results) == 20  # 16 organisation routes (K-08: + 4 tax statements) + 4 platform
    assert sum(1 for r in results if r.kind == "exempt") == 4
    assert [r.problems for r in results if not r.ok] == []


def test_confirm_posts_through_the_api_only_once(ctx: dict[str, Any]) -> None:
    api, url = ctx["api"], ctx["url"]
    api.post(f"{url}/compute", {}, format="json")
    api.post(f"{url}/confirm", {"version": 1, "attested": True}, format="json")
    with org_context(ctx["org"]):
        assert JournalEntry.objects.filter(source_type="corptax.provision").count() == 1
