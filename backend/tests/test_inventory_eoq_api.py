"""H-11-T11: EOQ APIs — the parameters grid (every-location + location rows, supplier lead time,
settings), the bulk edit (all rows or none, refusals per row), "derive from history", the engine's
suggestion with its explanation, the EOQ settings; feature key inventory.eoq (402 without
Inventory), RBAC, OpenAPI and the tenant sweep."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.accounts.models import User
from numo9.inventory.models import EoqParameters, MovementType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.eoq_helpers import eoq_params, preferred
from tests.movement_helpers import move, movement_books, sell

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]
D = Decimal


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = movement_books()
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["base"] = f"/api/v1/o/{books['org'].public_id}/inventory"
    return books


def call(ctx: dict[str, Any], method: str, url: str, body: Any = None, client: Any = None) -> Any:
    who = client or ctx["client"]
    target = f"{ctx['base']}/{url}"
    if method == "get":
        return who.get(target, body or {})
    return getattr(who, method)(target, body or {}, content_type="application/json")


def test_grid_lists_items_with_their_rows_and_settings(ctx: dict[str, Any]) -> None:
    eoq_params(ctx)
    eoq_params(ctx, location=ctx["store"], holding_mode="percent", holding_cost=D(30))
    preferred(ctx, lead_time_days=9)
    body = call(ctx, "get", "eoq-parameters").json()
    assert body["count"] == 3  # chair, lamp, table (code order)
    assert body["settings"]["default_service_level"] == "95"
    chair = [r for r in body["results"] if r["item"]["code"] == "CH-100"]
    assert [r["location"] and r["location"]["code"] for r in chair] == [None, "MTL"]
    assert chair[0]["annual_demand"] == "1200" and chair[0]["holding_mode"] == "amount"
    assert chair[0]["supplier_lead_time"] == 9 and chair[1]["holding_cost"] == "30"
    lamp = next(r for r in body["results"] if r["item"]["code"] == "LMP-30")
    assert lamp["id"] is None and lamp["holding_mode"] == "percent"
    found = call(ctx, "get", "eoq-parameters", {"q": "lamp"}).json()
    assert [r["item"]["code"] for r in found["results"]] == ["LMP-30"]


def test_bulk_edit_is_all_or_nothing(ctx: dict[str, Any]) -> None:
    chair, lamp = str(ctx["chair"].public_id), str(ctx["lamp"].public_id)
    bad = call(ctx, "put", "eoq-parameters", {"rows": [
        {"item": chair, "annual_demand": "1200", "ordering_cost": "50"},
        {"item": lamp, "holding_mode": "amount", "holding_cost": "0"},
        {"item": lamp, "location": str(ctx["store"].public_id), "service_level": "100"},
    ]})  # fmt: skip
    assert bad.status_code == 400
    assert bad.json()["code"] == "inventory.eoq.holding_zero"
    assert [(e["row"], e["field"]) for e in bad.json()["errors"]] == [
        (1, "holding_cost"),
        (2, "service_level"),
    ]
    with org_context(ctx["org"]):
        assert not EoqParameters.objects.exists()  # nothing saved
    good = call(ctx, "put", "eoq-parameters", {"rows": [
        {"item": chair, "annual_demand": "1200", "ordering_cost": "50", "holding_mode": "amount",
         "holding_cost": "2"},
        {"item": lamp, "location": str(ctx["store"].public_id), "lead_time_days": 5},
    ]})  # fmt: skip
    assert good.status_code == 200, good.content
    rows = good.json()["results"]
    assert rows[0]["annual_demand"] == "1200" and rows[0]["demand_source"] == "manual"
    assert [r["lead_time_days"] for r in rows if r["item"]["code"] == "LMP-30"] == [None, 5]
    removed = call(ctx, "put", "eoq-parameters", {"rows": [{"item": chair, "remove": True}]})
    assert removed.status_code == 200 and removed.json()["results"][0]["id"] is None


def test_derive_from_history_and_suggest(ctx: dict[str, Any], monkeypatch: Any) -> None:
    import numo9.inventory.eoq_derive as derive_module

    monkeypatch.setattr(derive_module, "today_of", lambda org: dt.date(2026, 11, 29))
    move(ctx, dt.date(2025, 11, 1), ("chair", "main", "500", MovementType.RECEIPT))
    for day in (dt.date(2026, 3, 2), dt.date(2026, 7, 15), dt.date(2026, 10, 5)):
        sell(ctx, "chair", "main", day, "100")
    derived = call(ctx, "post", "eoq-parameters/derive", {"items": [str(ctx["chair"].public_id)]})
    assert derived.status_code == 200, derived.content
    (row,) = derived.json()["results"]
    # velocity 300 / 365 = 0.8219 (H-10, 4 dp) × 365 = 299.9935
    assert row["demand_source"] == "derived" and row["annual_demand"] == "299.9935"
    assert row["derivation"]["window"] == 365

    with org_context(ctx["org"]):
        params = EoqParameters.objects.get()
        params.ordering_cost, params.holding_mode, params.holding_cost = D(50), "amount", D(2)
        params.save()
    answer = call(ctx, "get", "eoq/suggest", {"item": str(ctx["chair"].public_id)}).json()
    assert answer["status"] == "ok" and answer["eoq"] == "122.47"  # √(2 × 299.9935 × 50 / 2)
    assert answer["qty"] == "123" and answer["versions"]["inventory.eoq"]["version"] == 1
    assert answer["formulas"][0]["expression"] == "sqrt(2*D*S/H)"
    lamp = call(ctx, "get", "eoq/suggest", {"item": str(ctx["lamp"].public_id)}).json()
    assert lamp["status"] == "no_demand" and "LMP-30" in lamp["message"]
    missing = call(ctx, "get", "eoq/suggest", {"item": "nope"})
    assert missing.status_code == 400


def test_settings_round_trip_and_rbac(ctx: dict[str, Any]) -> None:
    body = call(ctx, "get", "eoq-settings").json()
    assert body == {
        "default_lead_time_days": 14, "default_service_level": "95",
        "default_ordering_cost": None, "default_holding_pct": "25", "derive_window": 365,
        "auto_draft": False, "digest_enabled": True,
    }  # fmt: skip
    wanted = {**body, "default_ordering_cost": "40", "derive_window": 180, "auto_draft": True}
    changed = call(ctx, "put", "eoq-settings", wanted)
    assert changed.status_code == 200
    assert (changed.json()["default_ordering_cost"], changed.json()["derive_window"]) == ("40", 180)
    wrong = call(ctx, "put", "eoq-settings", {**body, "derive_window": 30})
    assert wrong.status_code == 400
    seller = User.objects.create_user("sales@maple.ca", name="Seller")
    OrganisationMember.objects.create(organisation=ctx["org"], user=seller, role="sales")
    other = Client()
    other.force_login(seller)
    assert call(ctx, "get", "eoq-parameters", client=other).status_code == 200
    refused = call(ctx, "put", "eoq-settings", body, client=other)
    assert refused.status_code == 403


@pytest.mark.urls(__name__)
def test_without_inventory_the_402_names_inventory(ctx: dict[str, Any]) -> None:
    from rest_framework.test import APIClient

    from tests.entitlement_helpers import package, subscribe

    api = APIClient()
    api.force_authenticate(ctx["owner"])
    subscribe(ctx["org"], package("accounting_only", ["accounting"], "Accounting only"))
    for url in ("eoq-parameters", "eoq-settings"):
        response = api.get(f"{ctx['base']}/{url}")
        assert response.status_code == 402, url
        assert response.data["product"] == "inventory"
        assert response.data["feature"] == "inventory.eoq.read"


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    import yaml

    from numo9.tenancy.sweep import run_sweep

    paths = set(yaml.safe_load(ctx["client"].get("/api/schema/").content)["paths"])
    routes = ("eoq-parameters", "eoq-parameters/derive", "eoq/suggest", "eoq-settings")
    for route in routes:
        assert f"/api/v1/o/{{org}}/inventory/{route}" in paths, route
    results = run_sweep(urlconf=__name__)
    mine = [r for r in results if "eoq" in r.route]
    assert len(mine) == len(routes)
    assert [(r.route, r.problems) for r in mine if r.problems] == []
