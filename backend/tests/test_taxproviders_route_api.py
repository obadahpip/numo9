"""P-06-T15 — route settings API (radio cards, test connection, default source account):
``/api/v1/o/<org>/tax-payments/route`` (+ ``/test``), permissions ``tax.payment_route.view`` /
``.manage``, feature ``tax.payments``. Acceptance (API part): Test connection shows the provider's
health. The screen is covered by the frontend tests (vitest + Playwright)."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client, override_settings

from numo9.accounts.models import User
from numo9.taxproviders.models import ProviderCall, TaxPaymentRouteConfig
from numo9.taxproviders.stubserver import serve
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.eft_helpers import originator
from tests.entitlement_helpers import package, subscribe
from tests.loan_posting_helpers import chequing
from tests.taxprovider_helpers import org

pytestmark = pytest.mark.django_db
HTTP_STUB = {"route": "provider", "provider_key": "stub_http"}


def member(organisation: Any, email: str, role: str) -> User:
    user = User.objects.create_user(email, name=email.split("@")[0].title())
    OrganisationMember.objects.create(organisation=organisation, user=user, role=role)
    return user


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    a = org(chart=True)
    owner = member(a, "omar@maple.ca", "owner")
    return {
        "org": a,
        "owner": owner,
        "url": f"/api/v1/o/{a.public_id}/tax-payments/route",
        "bank": chequing(a),
    }


def test_get_defaults_to_assisted_with_choices(ctx: dict[str, Any]) -> None:
    body = browser(ctx["owner"]).get(ctx["url"]).json()
    assert (body["route"], body["saved"], body["assisted_always"]) == ("assisted_only", False, True)
    assert [r["value"] for r in body["routes"]] == ["provider", "bank_file", "assisted_only"]
    assert [p["key"] for p in body["providers"]] == ["stub", "stub_http"]  # production: flag off
    assert all(p["sandbox"] for p in body["providers"])
    assert body["bank_accounts"] == [{"id": str(ctx["bank"].public_id), "name": "RBC Chequing"}]
    assert body["can"] == {"manage": True}


def test_put_provider_route_with_default_account_then_test_connection(ctx: dict[str, Any]) -> None:
    client = browser(ctx["owner"])
    saved = client.put(
        ctx["url"],
        {"route": "provider", "provider_key": "stub", "source_account": str(ctx["bank"].public_id)},
        "application/json",
    )
    assert saved.status_code == 200
    assert (saved.json()["route"], saved.json()["provider_key"]) == ("provider", "stub")
    assert saved.json()["source_account"]["name"] == "RBC Chequing"
    tested = client.post(f"{ctx['url']}/test", {}, "application/json")
    assert tested.status_code == 200
    assert tested.json() == {
        "route": "provider",
        "provider_key": "stub",
        "ok": True,
        "configured": True,
        "message": "Sandbox — no money moves.",
        "latency_ms": None,
    }
    with org_context(ctx["org"]):
        assert ProviderCall.objects.filter(operation="health", provider_key="stub").count() == 1
        assert TaxPaymentRouteConfig.objects.count() == 1


def test_test_connection_over_http_reports_health_and_outage(ctx: dict[str, Any]) -> None:
    client = browser(ctx["owner"])
    running = serve("127.0.0.1", 0)
    url = f"http://127.0.0.1:{running.server_address[1]}"
    try:
        with override_settings(NUMO9_TAXPAY_STUB_URL=url):
            body = client.post(
                f"{ctx['url']}/test",
                {"route": "provider", "provider_key": "stub_http"},
                "application/json",
            ).json()
        assert (body["ok"], body["configured"], body["provider_key"]) == (True, True, "stub_http")
        assert isinstance(body["latency_ms"], int)
    finally:
        running.shutdown()
        running.server_close()
    with override_settings(NUMO9_TAXPAY_STUB_URL=url):  # the server is down now
        down = client.post(
            f"{ctx['url']}/test",
            {"route": "provider", "provider_key": "stub_http"},
            "application/json",
        ).json()
    assert (down["ok"], down["configured"]) == (False, True)
    with override_settings(NUMO9_TAXPAY_STUB_URL=""):
        unset = client.post(
            f"{ctx['url']}/test",
            {"route": "provider", "provider_key": "stub_http"},
            "application/json",
        ).json()
    assert (unset["ok"], unset["configured"]) == (False, False)


def test_bank_file_and_assisted_tests(ctx: dict[str, Any]) -> None:
    client = browser(ctx["owner"])
    client.put(ctx["url"], {"route": "bank_file", "bank_file_format": "cpa005"}, "application/json")
    missing = client.post(f"{ctx['url']}/test", {}, "application/json").json()
    assert (missing["ok"], missing["configured"]) == (False, False)
    eft = originator(ctx["org"])
    saved = client.put(
        ctx["url"],
        {
            "route": "bank_file",
            "bank_file_format": "cpa005",
            "bank_file_originator": str(eft.public_id),
        },
        "application/json",
    ).json()
    assert saved["bank_file_originator"]["name"] == "RBC payroll"
    ready = client.post(f"{ctx['url']}/test", {}, "application/json").json()
    assert ready["ok"] and "RBC payroll" in ready["message"]
    assisted = client.post(f"{ctx['url']}/test", {"route": "assisted_only"}, "application/json")
    assert assisted.json()["ok"] is True


def test_validation_errors(ctx: dict[str, Any]) -> None:
    client = browser(ctx["owner"])
    other = org("Other Co.", chart=True)
    cases = [
        ({"route": "provider"}, "provider_key", "taxproviders.route.provider_required"),
        ({"route": "provider", "provider_key": "production"}, "provider_key", None),
        ({"route": "wire"}, "route", "taxproviders.route.invalid"),
        (
            {"route": "assisted_only", "source_account": str(chequing(other).public_id)},
            "source_account",
            None,
        ),
    ]
    for body, field, _code in cases:
        response = client.put(ctx["url"], body, "application/json")
        assert response.status_code == 400, body
        assert field in response.json(), response.json()


def test_permissions_and_402(ctx: dict[str, Any]) -> None:
    clerk = member(ctx["org"], "pat@maple.ca", "employee")
    assert browser(clerk).get(ctx["url"]).status_code == 403
    subscribe(ctx["org"], package("payroll_only", ["payroll"]))
    read = browser(ctx["owner"]).get(ctx["url"])
    assert read.status_code == 402 and read.json()["feature"] == "tax.payments.read"
    write = browser(ctx["owner"]).put(ctx["url"], {"route": "assisted_only"}, "application/json")
    assert write.status_code == 402 and write.json()["feature"] == "tax.payments.write"


def test_tenant_sweep_and_openapi(ctx: dict[str, Any]) -> None:
    results = run_sweep(urlconf="tests.taxproviders_sweep_urls")
    assert sorted(r.kind for r in results) == ["exempt", "scoped", "scoped"]
    assert [r.problems for r in results if not r.ok] == []
    paths = browser(ctx["owner"]).get("/api/schema/", {"format": "json"}).json()["paths"]
    assert "/api/v1/o/{org}/tax-payments/route" in paths
    assert "/api/v1/o/{org}/tax-payments/route/test" in paths
