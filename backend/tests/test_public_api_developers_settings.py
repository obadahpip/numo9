"""W-01-T28 (backend) — the Settings › Developers API of the web app: the scope picker grouped by
product (out-of-package products marked and refused), API keys revealed once and revoked with a
typed confirmation (the key stops working at once), OAuth apps, webhook endpoints with secret
reveal / rotate / test event / delivery log / redeliver / disable / re-enable / remove; owners
and admins only; another organisation's rows are 404."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.public_api import delivery
from numo9.public_api.models import ApiKey
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.auth_helpers import make_user
from tests.entitlement_helpers import package, subscribe
from tests.public_api_helpers import bearer, org_and_owner
from tests.test_public_api_webhook_delivery import Sink

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    from numo9.packages.models import Package

    package("w01_essentials", ["accounting"], name="Essentials")
    org, owner = org_and_owner()
    subscribe(org, Package.objects.get(code="w01_essentials"))
    browser = Client()
    browser.force_login(owner)
    return {
        "org": org,
        "owner": owner,
        "browser": browser,
        "base": f"/api/v1/o/{org.public_id}/developers",
    }


@pytest.fixture
def sink(monkeypatch: pytest.MonkeyPatch) -> Sink:
    found = Sink()
    monkeypatch.setattr(delivery, "TRANSPORT", [found])
    return found


def call(ctx: dict[str, Any], verb: str, path: str, body: Any = None) -> Any:
    kwargs: dict[str, Any] = {}
    if body is not None:
        kwargs = {"data": body, "content_type": "application/json"}
    return getattr(ctx["browser"], verb)(f"{ctx['base']}{path}", **kwargs)


def test_scope_picker_groups_by_product_and_marks_the_package(ctx: dict[str, Any]) -> None:
    groups = {g["product"]: g for g in call(ctx, "get", "/scopes").json()["results"]}
    assert groups["accounting"]["in_package"] is True
    assert groups["payroll"]["in_package"] is False
    assert [s["name"] for s in groups["payroll"]["scopes"]] == ["payroll:read"]
    refused = call(ctx, "post", "/keys", {"name": "HR sync", "scopes": ["payroll:read"]})
    assert refused.status_code == 400
    assert "Payroll" in str(refused.json()["scopes"])


def test_key_revealed_once_and_revoked_with_typed_confirmation(ctx: dict[str, Any]) -> None:
    made = call(ctx, "post", "/keys", {"name": "ERP sync", "scopes": ["accounting:read"]})
    assert made.status_code == 201, made.content
    plain = made.json()["key"]
    assert plain.startswith("n9_live_") and made.json()["prefix"].endswith("…")
    listed = call(ctx, "get", "/keys").json()["results"]
    assert len(listed) == 1 and "key" not in listed[0] and plain not in repr(listed)
    api = Client()
    assert api.get("/api/public/v1/credential", headers=bearer(plain)).status_code == 200
    key_id = made.json()["id"]
    wrong = call(ctx, "post", f"/keys/{key_id}/revoke", {"confirm": "ERP"})
    assert wrong.status_code == 400
    assert api.get("/api/public/v1/credential", headers=bearer(plain)).status_code == 200
    done = call(ctx, "post", f"/keys/{key_id}/revoke", {"confirm": "ERP sync"})
    assert done.status_code == 200 and done.json()["active"] is False
    assert api.get("/api/public/v1/credential", headers=bearer(plain)).status_code == 401
    test_mode = call(
        ctx, "post", "/keys", {"name": "T", "scopes": ["accounting:read"], "mode": "test"}
    )
    assert test_mode.status_code == 400  # test keys only in a sandbox


def test_oauth_apps(ctx: dict[str, Any]) -> None:
    server = call(
        ctx,
        "post",
        "/oauth-apps",
        {"name": "Warehouse", "grant": "client_credentials", "scopes": ["accounting:read"]},
    )
    assert server.status_code == 201, server.content
    assert server.json()["client_secret"] and server.json()["client_id"]
    public = call(
        ctx,
        "post",
        "/oauth-apps",
        {
            "name": "Mobile",
            "grant": "authorization_code",
            "scopes": ["accounting:read"],
            "redirect_uris": ["https://app.example.com/cb"],
        },
    )
    assert public.status_code == 201 and public.json()["client_secret"] is None
    no_uri = call(
        ctx,
        "post",
        "/oauth-apps",
        {"name": "X", "grant": "authorization_code", "scopes": ["accounting:read"]},
    )
    assert no_uri.status_code == 400 and "redirect_uris" in no_uri.json()
    listed = call(ctx, "get", "/oauth-apps").json()["results"]
    assert {a["name"] for a in listed} == {"Warehouse", "Mobile"}
    gone = call(ctx, "post", f"/oauth-apps/{server.json()['id']}/disable", {"confirm": "Warehouse"})
    assert gone.status_code == 200 and gone.json()["active"] is False


def test_webhook_endpoint_lifecycle(ctx: dict[str, Any], sink: Sink) -> None:
    events = call(ctx, "get", "/webhook-events").json()["results"]
    assert "invoice.revised" in [e["type"] for e in events]
    http = call(
        ctx, "post", "/webhooks", {"url": "http://erp.example.com/h", "events": ["invoice.posted"]}
    )
    assert http.status_code == 400 and "url" in http.json()
    made = call(
        ctx,
        "post",
        "/webhooks",
        {"url": "https://erp.example.com/h", "events": ["invoice.revised"], "description": "ERP"},
    )
    assert made.status_code == 201, made.content
    hook_id, secret = made.json()["id"], made.json()["secret"]
    assert "secret" not in call(ctx, "get", "/webhooks").json()["results"][0]
    assert call(ctx, "get", f"/webhooks/{hook_id}/secret").json()["secret"] == secret
    patched = call(
        ctx, "patch", f"/webhooks/{hook_id}", {"events": ["invoice.revised", "invoice.posted"]}
    )
    assert patched.json()["events"] == ["invoice.posted", "invoice.revised"]
    rotated = call(ctx, "post", f"/webhooks/{hook_id}/rotate")
    assert rotated.json()["secret"] != secret and rotated.json()["rotating_until"]

    sink.statuses = [500]
    tested = call(ctx, "post", f"/webhooks/{hook_id}/test").json()
    assert tested["event_type"] == "webhook.test" and tested["status_code"] == 500
    assert tested["request_body"] and tested["response_excerpt"]
    log = call(ctx, "get", f"/webhooks/{hook_id}/deliveries").json()["results"]
    assert [d["id"] for d in log] == [tested["id"]]
    again = call(ctx, "post", f"/webhooks/{hook_id}/deliveries/{tested['id']}/redeliver").json()
    assert again["event_id"] == tested["event_id"] and again["status"] == "succeeded"
    detail = call(ctx, "get", f"/webhooks/{hook_id}/deliveries/{again['id']}").json()
    assert detail["attempt"] == 2

    off = call(ctx, "post", f"/webhooks/{hook_id}/disable").json()
    assert off["status"] == "disabled"
    on = call(ctx, "post", f"/webhooks/{hook_id}/enable").json()
    assert on["status"] == "active" and on["resent"] == 0
    assert call(ctx, "delete", f"/webhooks/{hook_id}").status_code == 204
    assert call(ctx, "get", f"/webhooks/{hook_id}").status_code == 404


def test_only_managers_and_tenant_isolation(ctx: dict[str, Any]) -> None:
    made = call(ctx, "post", "/keys", {"name": "ERP sync", "scopes": ["accounting:read"]}).json()
    clerk = make_user("clerk@maple.ca")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="sales")
    browser = Client()
    browser.force_login(clerk)
    assert browser.get(f"{ctx['base']}/keys").status_code == 403
    other, outsider = org_and_owner("Harbour Café", "sam@harbour.ca")
    theirs = Client()
    theirs.force_login(outsider)
    base = f"/api/v1/o/{other.public_id}/developers"
    assert (
        theirs.post(
            f"{base}/keys/{made['id']}/revoke", {"confirm": "ERP sync"}, "application/json"
        ).status_code
        == 404
    )
    with org_context(ctx["org"]):
        assert ApiKey.objects.get(public_id=made["id"]).is_active
