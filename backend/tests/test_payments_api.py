"""P-01-T13 — API ``/api/v1/o/<org>/payments/…`` (permission ``payments.gateway.view`` /
``.manage``, feature ``accounting.online_payments``). Acceptance: a gated organisation gets an
explicit 402.

Covers: not connected (steps at "connect", not-connected card, manage allowed for the owner);
connect → Express account + mapping + Account Session client secret, audit event; connect again →
same account; the status payload (verify step, banner with plain-language requirements, methods
with availability, mapping and choices, card); refresh → active, methods step; methods (wallets
need cards, an unavailable method refused, audit); mapping (valid change audited, invalid account
400 with the code, unknown id 400); onboarding link and dashboard link; Standard OAuth; health
card; 402 naming accounting.online_payments.read / .write for an organisation whose package lacks
Accounting (gap-06: an explicit gate, no redirect); 403 for a member without the permission; 409
before connecting; tenant sweep; OpenAPI paths.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.test import Client, override_settings

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.banking.services import create_bank_account
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, owned_org

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH, STRIPE_PUBLISHABLE_KEY="pk_test_123"):
        yield


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org, owner = owned_org()
    subscribe(org, package("essentials", ["accounting"]))
    bank = create_bank_account(org, type="chequing", display_name="Operating chequing", user=owner)
    base = f"/api/v1/o/{org.public_id}/payments/"
    return {"org": org, "owner": owner, "bank": bank, "base": base, "client": browser(owner)}


def patch(client: Client, url: str, body: dict[str, Any]) -> Any:
    return client.patch(url, body, content_type="application/json")


def audits(org: Any, action: str) -> int:
    with org_context(org):
        return AuditEvent.objects.filter(organisation=org, action=action).count()


def test_not_connected(ctx: dict[str, Any]) -> None:
    body = ctx["client"].get(f"{ctx['base']}gateway").json()
    assert body["connected"] is False and body["gateway"] is None
    assert body["steps"] == {"current": "connect", "done": []}
    assert body["card"]["state"] == "not_connected"
    assert body["can"] == {"manage": True} and body["publishable_key"] == "pk_test_123"
    assert ctx["client"].post(f"{ctx['base']}gateway/refresh").status_code == 409


def test_connect_onboard_refresh(ctx: dict[str, Any]) -> None:
    client, org = ctx["client"], ctx["org"]
    response = client.post(f"{ctx['base']}gateway/connect")
    assert response.status_code == 200
    body = response.json()
    account = body["gateway"]["account"]
    assert body["client_secret"].startswith("accs_secret_acct_")
    assert body["connected"] and body["steps"] == {"current": "verify", "done": ["connect"]}
    gateway = body["gateway"]
    assert (gateway["status"], gateway["mode"], gateway["topology"]) == (
        "onboarding",
        "test",
        "express",
    )
    assert "A bank account for payouts" in gateway["banner"]["items"]
    assert gateway["mapping"]["clearing_account"]["name"] == "Stripe Clearing"
    assert gateway["mapping"]["fee_account"]["code"] == "6040"
    assert gateway["mapping"]["payout_account"]["name"] == "Operating chequing"
    assert {c["name"] for c in gateway["choices"]["clearing_accounts"]} == {"Stripe Clearing"}
    assert "Operating chequing" in {c["name"] for c in gateway["choices"]["payout_accounts"]}
    assert audits(org, "payments.gateway.connected") == 1
    again = client.post(f"{ctx['base']}gateway/connect").json()
    assert again["gateway"]["account"] == account
    assert audits(org, "payments.gateway.connected") == 1
    FakeConnectGateway.set_account("account_active", next(iter(FakeConnectGateway.accounts)))
    refreshed = client.post(f"{ctx['base']}gateway/refresh").json()
    assert refreshed["gateway"]["status"] == "active" and refreshed["gateway"]["banner"] is None
    assert refreshed["steps"] == {"current": "methods", "done": ["connect", "verify"]}
    assert refreshed["card"]["state"] == "active"
    methods = {m["method"]: m for m in refreshed["gateway"]["methods"]}
    assert methods["card"]["enabled"] and methods["wallets"]["enabled"]
    assert not methods["acss_debit"]["enabled"] and methods["acss_debit"]["available"]
    link = client.post(f"{ctx['base']}gateway/onboarding-link", {}, "application/json").json()
    assert link["url"].startswith("https://connect.stripe.com/")
    refresh_call = [p for n, p in FakeConnectGateway.calls if n == "create_account_link"][-1]
    assert refresh_call["return_url"].endswith(
        f"/o/{org.public_id}/settings/payments?onboarding=done"
    )
    assert client.post(f"{ctx['base']}gateway/dashboard").json()["url"].endswith("/login")
    health = client.get(f"{ctx['base']}health").json()
    assert health["state"] == "active" and health["figures"]["pending_payout"] == "0.00"


def test_methods(ctx: dict[str, Any]) -> None:
    client = ctx["client"]
    client.post(f"{ctx['base']}gateway/connect")
    url = f"{ctx['base']}gateway/methods"
    assert patch(client, url, {"methods": ["wallets"]}).status_code == 400
    assert patch(client, url, {"methods": []}).status_code == 400
    assert patch(client, url, {"methods": ["bitcoin"]}).status_code == 400
    # account_new has every capability inactive: PAD can't be turned on yet
    refused = patch(client, url, {"methods": ["card", "acss_debit"]})
    assert refused.status_code == 400
    assert "Stripe hasn't enabled" in refused.json()["methods"][0]
    FakeConnectGateway.set_account("account_active", next(iter(FakeConnectGateway.accounts)))
    client.post(f"{ctx['base']}gateway/refresh")
    body = patch(client, url, {"methods": ["acss_debit", "card"]}).json()
    enabled = [m["method"] for m in body["gateway"]["methods"] if m["enabled"]]
    assert enabled == ["card", "acss_debit"]
    assert audits(ctx["org"], "payments.gateway.methods_changed") == 1


def test_mapping(ctx: dict[str, Any]) -> None:
    client, org = ctx["client"], ctx["org"]
    client.post(f"{ctx['base']}gateway/connect")
    with org_context(org):
        charges = Account.objects.get(code="6030")
        revenue = Account.objects.filter(type="revenue").first()
    url = f"{ctx['base']}gateway/mapping"
    body = patch(client, url, {"fee_account": str(charges.public_id)}).json()
    assert body["gateway"]["mapping"]["fee_account"]["code"] == "6030"
    assert audits(org, "payments.gateway.mapping_changed") == 1
    bad = patch(client, url, {"fee_account": str(revenue.public_id)})  # type: ignore[union-attr]
    assert bad.status_code == 400 and bad.json()["code"] == ["payments.mapping.fee_invalid"]
    unknown = patch(client, url, {"payout_account": "00000000-0000-0000-0000-000000000000"})
    assert unknown.status_code == 400 and "payout_account" in unknown.json()


def test_standard_oauth(ctx: dict[str, Any]) -> None:
    body = (
        ctx["client"]
        .post(f"{ctx['base']}gateway/connect-standard", {"code": "ac_123"}, "application/json")
        .json()
    )
    assert body["gateway"]["topology"] == "standard" and body["gateway"]["status"] == "active"


@pytest.mark.gap("gap-06")
def test_402_without_accounting(ctx: dict[str, Any]) -> None:
    from numo9.entitlements.models import Subscription

    with org_context(ctx["org"]):
        current = Subscription.objects.get()
        current.package = package("payroll_only", ["payroll"])
        current.save()
    client = ctx["client"]
    read = client.get(f"{ctx['base']}gateway")
    assert read.status_code == 402 and read.json()["feature"] == "accounting.online_payments.read"
    assert client.get(f"{ctx['base']}health").status_code == 402
    write = client.post(f"{ctx['base']}gateway/connect")
    assert (
        write.status_code == 402 and write.json()["feature"] == "accounting.online_payments.write"
    )
    assert "Location" not in write  # explicit gate, never a redirect


def test_403_without_the_permission(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("clerk@maple.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    assert browser(clerk).get(f"{ctx['base']}gateway").status_code == 403
    sales = User.objects.create_user("sales@maple.ca", name="Sales")
    OrganisationMember.objects.create(organisation=ctx["org"], user=sales, role="sales")
    assert browser(sales).post(f"{ctx['base']}gateway/connect").status_code == 403


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.payments_sweep_urls")
    assert len(results) == 32  # P-03 shop + sales, P-05 refunds & disputes, D-08 pay-link settings
    assert [r.problems for r in results if not r.ok] == []


def test_openapi_paths(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for suffix in ("gateway", "health", "gateway/connect", "gateway/methods", "gateway/mapping"):
        assert f"/api/v1/o/{{org}}/payments/{suffix}" in paths
