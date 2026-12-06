"""W-01-T27 — the request log: every public API call with a credential is one row (credential,
method, path without query string, status, latency, request id — no body), the Settings ›
Developers log viewer lists them newest first with filters, rows expire after 30 days, and
another organisation sees nothing."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.public_api.models import ApiRequestLog
from numo9.public_api.requestlog import purge_expired
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.public_api_helpers import bearer, issue_key, org_and_owner

pytestmark = pytest.mark.django_db
API = "/api/public/v1"


@pytest.fixture
def ctx() -> dict[str, Any]:
    org, owner = org_and_owner()
    key, plain = issue_key(org, ["accounting:read"], created_by=owner, name="ERP sync")
    browser = Client()
    browser.force_login(owner)
    return {"org": org, "owner": owner, "key": key, "plain": plain, "browser": browser}


def log_url(ctx: dict[str, Any], query: str = "") -> str:
    return f"/api/v1/o/{ctx['org'].public_id}/developers/request-log{query}"


def test_calls_are_logged_without_bodies_and_listed(ctx: dict[str, Any]) -> None:
    client = Client()
    ok = client.get(
        f"{API}/contacts?limit=5&email=ana@example.com",
        headers={**bearer(ctx["plain"]), "X-Request-ID": "req-abc-12345"},
    )
    assert ok.status_code == 200
    denied = client.post(
        f"{API}/contacts",
        data={"display_name": "Ana Silva"},
        content_type="application/json",
        headers=bearer(ctx["plain"]),
    )
    assert denied.status_code == 403  # scope missing
    client.get(f"{API}/organisation")  # no credential: 401, not logged (no organisation)
    with org_context(ctx["org"]):
        rows = list(ApiRequestLog.objects.order_by("pk"))
    assert [(r.method, r.path, r.status_code) for r in rows] == [
        ("GET", "/api/public/v1/contacts", 200),
        ("POST", "/api/public/v1/contacts", 403),
    ]
    first = rows[0]
    assert first.credential_kind == "api_key" and first.credential_id == str(ctx["key"].public_id)
    assert first.credential_name == "ERP sync" and first.request_id == "req-abc-12345"
    assert first.latency_ms >= 0
    stored = repr([vars(r) for r in rows])
    assert "ana@example.com" not in stored and "Ana Silva" not in stored

    listed = ctx["browser"].get(log_url(ctx))
    assert listed.status_code == 200, listed.content
    body = listed.json()
    assert [r["status_code"] for r in body["results"]] == [403, 200]  # newest first
    assert body["results"][1]["path"] == "/api/public/v1/contacts"
    errors = ctx["browser"].get(log_url(ctx, "?status=4xx")).json()["results"]
    assert [r["method"] for r in errors] == ["POST"]
    mine = ctx["browser"].get(log_url(ctx, f"?credential={ctx['key'].public_id}")).json()
    assert len(mine["results"]) == 2
    page = ctx["browser"].get(log_url(ctx, "?limit=1")).json()
    assert page["has_more"] and page["next_before"]
    assert ctx["browser"].get(log_url(ctx, "?status=bad")).status_code == 400


def test_retention_30_days(ctx: dict[str, Any]) -> None:
    Client().get(f"{API}/credential", headers=bearer(ctx["plain"]))
    Client().get(f"{API}/credential", headers=bearer(ctx["plain"]))
    with org_context(ctx["org"]):
        old = ApiRequestLog.objects.order_by("pk").first()
        assert old is not None
        ApiRequestLog.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - dt.timedelta(days=31)
        )
    assert purge_expired(ctx["org"]) == 1
    with org_context(ctx["org"]):
        assert ApiRequestLog.objects.count() == 1


def test_viewer_is_for_settings_managers_and_isolated(ctx: dict[str, Any]) -> None:
    Client().get(f"{API}/credential", headers=bearer(ctx["plain"]))
    other, outsider = org_and_owner("Harbour Café", "sam@harbour.ca")
    browser = Client()
    browser.force_login(outsider)
    assert browser.get(log_url(ctx)).status_code in (403, 404)
    assert (
        browser.get(f"/api/v1/o/{other.public_id}/developers/request-log").json()["results"] == []
    )
    from tests.auth_helpers import make_user

    clerk = make_user("clerk@maple.ca")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="sales")
    viewer = Client()
    viewer.force_login(clerk)
    assert viewer.get(log_url(ctx)).status_code == 403
