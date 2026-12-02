"""H-07-T11 — APIs: reorder rules, alerts, suggestions, create POs, stock takes (report endpoints
are the K-01 runner's, covered by the report tests).

Acceptance: OpenAPI documents every route; tenant sweep clean; RBAC (a sales person sees but can't
change rules, can't approve a count); the item's rules saved in one PUT (removed ones soft-deleted,
alerts re-evaluated on commit); alerts listed with counts; suggestions grouped with the row
figures; draft POs created (201) and refused without a supplier (400 with the code); a stock take
through the API with the snapshot hidden while blind, the counter refused approval (403), approved
by the owner."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.accounts.models import User
from numo9.inventory.models import ReorderRule
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.reorder_helpers import item, reorder_books, rule, stock, supplier

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]
D = Decimal


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = reorder_books()
    chair = item(books, "CH-100", "Oak dining chair", purchase_price=D("17"))
    supplier(books, chair, last_cost=D("18.50"))
    stock(books, chair, "12")
    rule(books, chair, reorder_point=D(20), reorder_qty=D(48))
    glue = item(books, "GL-100", "Wood glue", purchase_price=D("3"))
    rule(books, glue, reorder_point=D(10), reorder_qty=D(20))
    books["client"] = client_for(books["owner"])
    books["inv"] = f"/api/v1/o/{books['org'].public_id}/inventory"
    seller = User.objects.create_user("sales@refined.ca", name="Seller")
    OrganisationMember.objects.create(organisation=books["org"], user=seller, role="sales")
    books["seller"] = seller
    return books


def client_for(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def call(ctx: dict[str, Any], method: str, url: str, data: Any = None, user: Any = None) -> Any:
    client = client_for(user) if user is not None else ctx["client"]
    target = f"{ctx['inv']}/{url}"
    if method == "get":
        return client.get(target, data or {})
    return getattr(client, method)(target, data or {}, content_type="application/json")


def ok(response: Any, code: int = 200) -> Any:
    assert response.status_code == code, response.content
    return response.json() if response.content else None


def test_item_rules_put_and_get(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    chair = ctx["CH-100"]
    url = f"items/{chair.public_id}/reorder-rules"
    body = ok(call(ctx, "get", url))
    by_code = {row["location"]["code"]: row for row in body["locations"]}
    assert set(by_code) == {"MAIN", "MTL", "CGY"} and body["tracked"] is True
    assert by_code["MAIN"]["rule"]["reorder_point"] == "20" and by_code["MAIN"]["on_hand"] == "12"
    assert by_code["MTL"]["rule"] is None
    store, third = ctx["store"], ctx["third"]
    with django_capture_on_commit_callbacks(execute=True):
        saved = ok(
            call(
                ctx,
                "put",
                url,
                {
                    "rules": [
                        {
                            "location": str(store.public_id),
                            "reorder_point": "6",
                            "reorder_qty": "12",
                            "alert_on": "available",
                        },
                        {
                            "location": str(third.public_id),
                            "reorder_point": "0",
                            "reorder_qty": "0",
                        },
                    ]
                },
            )
        )
    rows = {row["location"]["code"]: row for row in saved["locations"]}
    assert rows["MAIN"]["rule"] is None  # not listed: removed
    assert rows["MTL"]["rule"]["alert_on"] == "available"
    # 0 available < 6: evaluated once the save commits.
    after = {r["location"]["code"]: r for r in ok(call(ctx, "get", url))["locations"]}
    assert after["MTL"]["alert"]["status"] == "open" and after["CGY"]["alert"] is None
    with org_context(ctx["org"]):
        assert ReorderRule._base_manager.filter(item=chair, deleted_at__isnull=False).count() == 1
    refused = call(
        ctx,
        "put",
        url,
        {"rules": [{"location": str(store.public_id), "reorder_point": "6", "max_level": "2"}]},
    )
    assert (
        refused.status_code == 400 and refused.json()["code"] == "inventory.reorder.max_below_point"
    )
    assert call(ctx, "put", url, {"rules": []}, user=ctx["seller"]).status_code == 403
    listed = ok(call(ctx, "get", "reorder-rules", {"item": str(chair.public_id)}))
    assert [r["location"]["code"] for r in listed["results"]] == ["CGY", "MTL"]


def test_alerts_and_suggestions(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    from numo9.inventory.reorder import evaluate_all

    evaluate_all(ctx["org"])
    alerts = ok(call(ctx, "get", "low-stock-alerts"))
    assert alerts["counts"]["open"] == 2 and alerts["items_below"] == 2
    assert {a["item"]["code"] for a in alerts["results"]} == {"CH-100", "GL-100"}
    body = ok(call(ctx, "get", "reorder/suggestions"))
    assert body["count"] == 2
    assert [g["supplier"]["name"] if g["supplier"] else None for g in body["groups"]] == [
        "Cedar Supply Co.",
        None,
    ]
    row = body["groups"][0]["rows"][0]
    assert (row["item"]["code"], row["qty"], row["unit_cost"], row["amount"]) == (
        "CH-100",
        "48",
        "18.5000",
        "888.00",
    )
    assert row["eoq_status"] == "off" and row["on_order"] == "0"


def test_create_purchase_orders(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        chair_rule = ReorderRule.objects.get(item__code="CH-100")
        glue_rule = ReorderRule.objects.get(item__code="GL-100")
    refused = call(
        ctx, "post", "reorder/purchase-orders", {"lines": [{"rule": str(glue_rule.public_id)}]}
    )
    assert refused.status_code == 400 and refused.json()["code"] == "inventory.reorder.no_supplier"
    made = ok(
        call(
            ctx,
            "post",
            "reorder/purchase-orders",
            {
                "lines": [
                    {"rule": str(chair_rule.public_id)},
                    {
                        "rule": str(glue_rule.public_id),
                        "supplier": str(ctx["other"].public_id),
                        "qty": "25",
                    },
                ]
            },
        ),
        201,
    )
    assert [(o["supplier"]["name"], o["lines"], o["status"]) for o in made["orders"]] == [
        ("Cedar Supply Co.", 1, "draft"),
        ("Maple Hardware Ltd", 1, "draft"),
    ]
    assert (
        made["orders"][0]["total"].startswith("888")
        and "/purchases/orders/" in made["orders"][0]["url"]
    )
    assert (
        call(
            ctx,
            "post",
            "reorder/purchase-orders",
            {"lines": [{"rule": str(chair_rule.public_id)}]},
            user=ctx["seller"],
        ).status_code
        == 403
    )


def test_stock_take_workflow(ctx: dict[str, Any]) -> None:
    counter = User.objects.create_user("count@refined.ca", name="Counter")
    OrganisationMember.objects.create(organisation=ctx["org"], user=counter, role="admin")
    created = ok(call(ctx, "post", "stock-takes", {"location": str(ctx["main"].public_id)}), 201)
    assert created["status"] == "draft" and created["blind"] is True
    url = f"stock-takes/{created['id']}"
    started = ok(call(ctx, "post", f"{url}/start"))
    assert started["number"] == "ST-0001" and started["show_system"] is False
    (line,) = started["lines"]
    assert line["item"]["code"] == "CH-100" and line["snapshot_qty"] is None  # blind
    counted = ok(
        call(
            ctx,
            "post",
            f"{url}/count",
            {"lines": [{"id": line["id"], "counted_qty": "10"}]},
            user=counter,
        )
    )
    assert counted["lines"][0]["counted_qty"] == "10" and counted["summary"]["counted"] == 1
    added = ok(
        call(
            ctx,
            "post",
            f"{url}/lines",
            {"item": str(ctx["GL-100"].public_id), "qty": "4"},
            user=counter,
        )
    )
    assert added["summary"]["lines"] == 2
    submitted = ok(call(ctx, "post", f"{url}/submit", user=counter))
    assert submitted["show_system"] is True
    assert {ln["item"]["code"]: ln["variance"] for ln in submitted["lines"]} == {
        "CH-100": "-2",
        "GL-100": "4",
    }
    as_counter = ok(call(ctx, "get", url, user=counter))
    assert as_counter["can_approve"] is False
    refused = call(ctx, "post", f"{url}/approve", user=counter)
    assert (
        refused.status_code == 403 and refused.json()["code"] == "inventory.stocktake.same_person"
    )
    assert call(ctx, "post", f"{url}/approve", user=ctx["seller"]).status_code == 403
    approved = ok(call(ctx, "post", f"{url}/approve"))
    assert approved["status"] == "approved" and approved["adjustment"]["number"].startswith("ADJ-")
    again = call(ctx, "post", f"{url}/start")
    assert again.status_code == 409 and again.json()["code"] == "inventory.stocktake.status"
    listing = ok(call(ctx, "get", "stock-takes"))
    assert listing["counts"]["approved"] == 1 and listing["results"][0]["number"] == "ST-0001"
    settings = ok(call(ctx, "put", "stock-take-settings", {"separate_approver": False}))
    assert settings == {"separate_approver": False}


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    import yaml

    paths = set(yaml.safe_load(ctx["client"].get("/api/schema/").content)["paths"])
    for route in (
        "/api/v1/o/{org}/inventory/reorder-rules",
        "/api/v1/o/{org}/inventory/items/{public_id}/reorder-rules",
        "/api/v1/o/{org}/inventory/low-stock-alerts",
        "/api/v1/o/{org}/inventory/reorder/suggestions",
        "/api/v1/o/{org}/inventory/reorder/purchase-orders",
        "/api/v1/o/{org}/inventory/stock-take-settings",
        "/api/v1/o/{org}/inventory/stock-takes",
        "/api/v1/o/{org}/inventory/stock-takes/{public_id}",
        "/api/v1/o/{org}/inventory/stock-takes/{public_id}/approve",
    ):
        assert route in paths, route
    results = run_sweep(urlconf=__name__)
    assert [(r.route, r.problems) for r in results if r.problems] == []
