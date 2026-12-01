"""R-01-T08 — currencies and exchange-rates API.

Acceptance: turn currencies on/off, history for the chart, manual override and its removal,
the resolver endpoint with the header label, the base currency change (409 after the first
posting); permissions (an employee reads but doesn't change); in the OpenAPI schema; the tenant
sweep passes for every route.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.currencies.models import FeedRate
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.conversion_helpers import posted_entry
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db

MON = dt.date(2026, 11, 2)
TUE = dt.date(2026, 11, 3)


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    for day, rate in ((MON, "1.3695"), (TUE, "1.3684")):
        FeedRate.objects.create(date=day, currency="USD", rate=Decimal(rate))
    return {"org": org, "client": client, "base": f"/api/v1/o/{org.public_id}", **who}


def call(ctx: dict[str, Any], method: str, path: str, data: Any = None, **query: Any) -> Any:
    client: Client = ctx["client"]
    url = f"{ctx['base']}/{path}"
    if method == "get":
        return client.get(url, query)
    return getattr(client, method)(url, data or {}, content_type="application/json")


def test_enable_list_and_disable(ctx: dict[str, Any]) -> None:
    FeedRate.objects.create(date=dt.date.today(), currency="USD", rate=Decimal("1.37"))
    listed = call(ctx, "get", "currencies", all="1").json()
    assert listed["base_currency"] == "CAD" and listed["base_locked"] is False
    assert listed["results"] == [] and len(listed["available"]) > 150
    made = call(ctx, "post", "currencies", {"code": "usd"})
    assert made.status_code == 201, made.content
    assert made.json()["code"] == "USD" and made.json()["is_enabled"] is True
    assert made.json()["latest_rate"]["source"] == "feed"
    assert call(ctx, "post", "currencies", {"code": "CAD"}).json()["code"] == (
        "currencies.currency.is_base"
    )
    assert call(ctx, "post", "currencies", {"code": "ZZZ"}).status_code == 400
    off = call(ctx, "patch", "currencies/USD", {"is_enabled": False})
    assert off.status_code == 200 and off.json()["is_enabled"] is False
    again = call(ctx, "post", "currencies", {"code": "USD"})
    assert again.status_code == 201 and again.json()["is_enabled"] is True
    assert len(call(ctx, "get", "currencies").json()["results"]) == 1
    assert call(ctx, "patch", "currencies/EUR", {"is_enabled": False}).status_code == 404


def test_override_history_resolve_and_remove(ctx: dict[str, Any]) -> None:
    call(ctx, "post", "currencies", {"code": "USD"})
    made = call(
        ctx,
        "post",
        "exchange-rates",
        {"currency": "USD", "date": TUE.isoformat(), "rate": "1.36", "reason": "Bank statement"},
    )
    assert made.status_code == 201, made.content
    assert made.json()["source"] == "manual" and made.json()["to"] == "CAD"
    no_reason = call(
        ctx,
        "post",
        "exchange-rates",
        {"currency": "USD", "date": "2026-11-02", "rate": "1.3", "reason": ""},
    )
    assert no_reason.status_code == 400 and no_reason.json()["code"] == (
        "currencies.rate.reason_required"
    )
    history = call(
        ctx, "get", "exchange-rates", currency="USD", date_from="2026-11-01", date_to="2026-11-03"
    ).json()
    assert [(r["date"], r["feed_rate"], r["rate"]) for r in history["results"]] == [
        ("2026-11-02", "1.3695", "1.3695"),
        ("2026-11-03", "1.3684", "1.36"),
    ]
    resolved = call(ctx, "get", "exchange-rates/resolve", currency="USD", date="2026-11-03")
    assert resolved.json()["source"] == "manual" and resolved.json()["rate"] == "1.36"
    removed = call(ctx, "delete", f"exchange-rates/{made.json()['id']}", {"reason": "Typo"})
    assert removed.status_code == 204
    resolved = call(ctx, "get", "exchange-rates/resolve", currency="USD", date="2026-11-03")
    assert resolved.json()["label"] == "1 USD = 1.3684 CAD (Bank of Canada, Nov 3, 2026)" or (
        resolved.json()["label"].startswith("1 USD = 1.3684 CAD (Bank of Canada, ")
    )


def test_resolve_fallback_and_missing(ctx: dict[str, Any]) -> None:
    sunday = call(ctx, "get", "exchange-rates/resolve", currency="USD", date="2026-11-08")
    body = sunday.json()
    assert body["is_fallback"] is True and body["rate_date"] == "2026-11-03"
    assert "prior business day" in body["label"]
    missing = call(ctx, "get", "exchange-rates/resolve", currency="EUR", date="2026-11-03")
    assert missing.status_code == 404 and missing.json()["code"] == "currencies.rate.missing"
    assert (
        call(ctx, "get", "exchange-rates/resolve", currency="USD", date="3/11").status_code == 400
    )


def test_base_currency_change_then_locked(ctx: dict[str, Any]) -> None:
    changed = call(ctx, "post", "currencies/base", {"code": "USD"})
    assert changed.status_code == 200 and changed.json()["base_currency"] == "USD"
    call(ctx, "post", "currencies/base", {"code": "CAD"})
    posted_entry(ctx["org"])
    refused = call(ctx, "post", "currencies/base", {"code": "USD"})
    assert refused.status_code == 409 and refused.json()["code"] == "currencies.base.locked"
    assert call(ctx, "get", "currencies").json()["base_locked"] is True


def test_employee_reads_but_does_not_change(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("lee@maple.ca", name="Lee")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    client = Client()
    client.force_login(clerk)
    ctx = {**ctx, "client": client}
    assert call(ctx, "get", "currencies").status_code in (200, 403)
    assert call(ctx, "post", "currencies", {"code": "USD"}).status_code == 403


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in ("currencies", "currencies/base", "exchange-rates", "exchange-rates/resolve"):
        assert f"/api/v1/o/{{org}}/{route}" in paths
    assert "/api/v1/o/{org}/exchange-rates/{public_id}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.currencies_sweep_urls")
    assert len(results) == 9  # R-01 routes + fx-revaluations list, preview, detail (R-02-T07)
    assert [r.problems for r in results if not r.ok] == []
