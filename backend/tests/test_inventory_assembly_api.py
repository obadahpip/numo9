"""H-08-T07 — assembly APIs: bills of materials (create, cycle refusal, edit drafts only,
activate, new version, archive, delete), roll-up and max-buildable, builds (draft, edit, post with
the 409 shortage list, unbuild, delete drafts only); RBAC (view / manage / post), OpenAPI and the
tenant sweep."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.accounts.models import User
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.assembly_helpers import assembly_books, receive, stock_dining_set

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]
D = Decimal


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = assembly_books()
    stock_dining_set(books)
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["inv"] = f"/api/v1/o/{books['org'].public_id}/inventory"
    return books


def call(ctx: dict[str, Any], method: str, url: str, data: Any = None, client: Any = None) -> Any:
    target = f"{ctx['inv']}/{url}"
    if method == "get":
        return (client or ctx["client"]).get(target, data or {})
    return getattr(client or ctx["client"], method)(
        target, data or {}, content_type="application/json"
    )


def ok(response: Any, code: int = 200) -> Any:
    assert response.status_code == code, response.content
    return response.json() if response.content else None


def uid(ctx: dict[str, Any], key: str) -> str:
    return str(ctx[key].public_id)


def dining_set(ctx: dict[str, Any], **extra: Any) -> dict[str, Any]:
    body = {
        "item": uid(ctx, "set"),
        "effective_from": "2026-11-01",
        "lines": [
            {"component": uid(ctx, "table"), "qty": "1"},
            {"component": uid(ctx, "chair"), "qty": "4"},
            {"component": uid(ctx, "kit"), "qty": "1", "scrap_pct": "5"},
            {"component": uid(ctx, "glue"), "qty": "0.25", "scrap_pct": "2"},
        ],
        **extra,
    }
    return ok(call(ctx, "post", "boms", body), 201)  # type: ignore[no-any-return]


def test_bom_lifecycle_and_cycle_refusal(ctx: dict[str, Any]) -> None:
    labour = {"labour_cost": "25", "absorption_account": str(ctx["cogs"].public_id)}
    bom = dining_set(ctx, **labour)
    assert bom["version"] == 1 and bom["status"] == "draft" and len(bom["lines"]) == 4
    assert bom["lines"][2]["gross_qty"] == "1.05" and bom["labour_cost"] == "25"
    cycle = call(
        ctx,
        "post",
        "boms",
        {"item": uid(ctx, "table"), "lines": [{"component": uid(ctx, "set"), "qty": "1"}]},
    )
    assert cycle.status_code == 400 and cycle.json()["code"] == "inventory.bom.cycle"
    assert "TB-200 → SET-5 → TB-200" in cycle.json()["detail"]
    own = call(
        ctx, "patch", f"boms/{bom['id']}", {"lines": [{"component": uid(ctx, "set"), "qty": "1"}]}
    )
    assert own.json()["code"] == "inventory.bom.self_reference"
    ok(call(ctx, "patch", f"boms/{bom['id']}", {"notes": "Oak, satin finish"}))
    live = ok(call(ctx, "post", f"boms/{bom['id']}/activate"))
    assert live["status"] == "active"
    locked = call(ctx, "patch", f"boms/{bom['id']}", {"notes": "x"})
    assert locked.status_code == 409 and locked.json()["code"] == "inventory.bom.not_draft"
    assert call(ctx, "delete", f"boms/{bom['id']}").status_code == 409
    copy = ok(
        call(ctx, "post", f"boms/{bom['id']}/new-version", {"effective_from": "2026-12-15"}), 201
    )
    assert copy["version"] == 2 and copy["status"] == "draft" and len(copy["lines"]) == 4
    listed = ok(call(ctx, "get", "boms", {"item": uid(ctx, "set")}))["results"]
    assert [(b["version"], b["status"]) for b in listed] == [(2, "draft"), (1, "active")]
    assert [
        b["version"] for b in ok(call(ctx, "get", "boms", {"status": "active"}))["results"]
    ] == [1]
    assert call(ctx, "get", "boms", {"status": "nope"}).status_code == 400
    assert call(ctx, "delete", f"boms/{copy['id']}").status_code == 204
    assert ok(call(ctx, "post", f"boms/{bom['id']}/archive"))["status"] == "archived"
    assert call(ctx, "post", f"boms/{bom['id']}/archive").status_code == 409


def test_roll_up_and_max_buildable(ctx: dict[str, Any]) -> None:
    labour = {"labour_cost": "25", "absorption_account": str(ctx["cogs"].public_id)}
    bom = dining_set(ctx, **labour)
    rolled = ok(call(ctx, "get", f"boms/{bom['id']}/roll-up", {"date": "2026-11-20"}))
    assert (rolled["components"], rolled["labour"], rolled["total"]) == (
        "450.32",
        "25.00",
        "475.32",
    )
    assert [line["cost"] for line in rolled["lines"]] == ["212.40", "231.80", "3.26", "2.86"]
    assert rolled["location"]["code"] == ctx["main"].code
    ten = ok(
        call(ctx, "get", f"boms/{bom['id']}/roll-up", {"quantity": "10", "date": "2026-11-20"})
    )
    assert (ten["total"], ten["unit_cost"]) == ("4753.11", "475.311")
    assert call(ctx, "get", f"boms/{bom['id']}/roll-up", {"quantity": "0"}).status_code == 400
    most = ok(call(ctx, "get", f"boms/{bom['id']}/max-buildable"))
    assert most["quantity"] == "2" and most["limiting"]["code"] == "HW-12"
    assert [c["can_build"] for c in most["components"]] == ["9", "6", "2", "376"]
    store = ok(call(ctx, "get", f"boms/{bom['id']}/max-buildable", {"location": uid(ctx, "store")}))
    assert store["quantity"] == "0" and store["limiting"]["code"] == "TB-200"


def test_build_post_shortage_and_unbuild(ctx: dict[str, Any]) -> None:
    bom = dining_set(ctx)
    ok(call(ctx, "post", f"boms/{bom['id']}/activate"))
    draft = ok(
        call(
            ctx, "post", "builds", {"item": uid(ctx, "set"), "quantity": "3", "date": "2026-11-20"}
        ),
        201,
    )
    assert draft["status"] == "draft" and draft["bom"]["version"] == 1
    assert [line["needed"] for line in draft["lines"]] == ["3", "12", "3.15", "0.765"]
    short = call(ctx, "post", f"builds/{draft['id']}/post")
    assert short.status_code == 409 and short.json()["code"] == "inventory.build.insufficient"
    assert short.json()["shortages"] == [
        {"component": short.json()["shortages"][0]["component"], "on_hand": "3", "needed": "3.15"}
    ]
    assert short.json()["shortages"][0]["component"]["code"] == "HW-12"
    edited = ok(
        call(ctx, "patch", f"builds/{draft['id']}", {"quantity": "2", "version": draft["version"]})
    )
    stale = call(
        ctx, "patch", f"builds/{draft['id']}", {"quantity": "1", "version": draft["version"]}
    )
    assert stale.status_code == 400 and stale.json()["code"] == "inventory.document.conflict"
    assert [line["needed"] for line in edited["lines"]] == ["2", "8", "2.1", "0.51"]
    posted = ok(call(ctx, "post", f"builds/{draft['id']}/post"))
    assert posted["number"] == "BLD-0001" and posted["status"] == "posted"
    assert posted["components_cost"] == "900.62" and posted["total_cost"] == "900.62"
    gone = call(ctx, "delete", f"builds/{draft['id']}")
    assert gone.status_code == 400 and gone.json()["code"] == "inventory.document.not_draft"
    moves = ok(call(ctx, "get", posted["movements_url"]))
    assert moves["count"] == 5
    assert {m["source"]["label"] for m in moves["results"]} == {"Build BLD-0001"}
    listed = ok(call(ctx, "get", "builds", {"status": "posted"}))
    assert [b["number"] for b in listed["results"]] == ["BLD-0001"] and listed["counts"][
        "posted"
    ] == 1
    assert ok(call(ctx, "get", "builds", {"q": "BLD-0001"}))["results"][0]["id"] == draft["id"]
    assert call(ctx, "post", f"builds/{draft['id']}/unbuild", {}).status_code == 400
    undone = ok(call(ctx, "post", f"builds/{draft['id']}/unbuild", {"reason": "Wrong finish"}))
    assert undone["status"] == "reversed" and undone["reversal_reason"] == "Wrong finish"
    other = ok(call(ctx, "post", "builds", {"item": uid(ctx, "set"), "quantity": "1"}), 201)
    assert call(ctx, "delete", f"builds/{other['id']}").status_code == 204
    no_bom = call(ctx, "post", "builds", {"item": uid(ctx, "table"), "quantity": "1"})
    assert no_bom.status_code == 400 and no_bom.json()["code"] == "inventory.build.no_bom"


def test_tracked_component_lines_carry_their_tracking(ctx: dict[str, Any]) -> None:
    from tests.inventory_helpers import tracked_item
    from tests.tracking_helpers import serials, with_mode

    ctx["sn"] = with_mode(tracked_item(ctx["org"], "HW-SN", name="Serial kit"), "serial")
    receive(ctx, "sn", "2", "3.10", tracking=serials("K-1", "K-2"))
    bom = ok(
        call(
            ctx,
            "post",
            "boms",
            {"item": uid(ctx, "set"), "lines": [{"component": uid(ctx, "sn"), "qty": "1"}]},
        ),
        201,
    )
    ok(call(ctx, "post", f"boms/{bom['id']}/activate"))
    lines = [{"component": uid(ctx, "sn"), "tracking": {"serials": ["K-2"]}}]
    draft = ok(
        call(ctx, "post", "builds", {"item": uid(ctx, "set"), "quantity": "1", "lines": lines}), 201
    )
    assert draft["lines"][0]["tracking"] == {"serials": ["K-2"]}
    assert ok(call(ctx, "post", f"builds/{draft['id']}/post"))["status"] == "posted"


def test_permissions(ctx: dict[str, Any]) -> None:
    bom = dining_set(ctx)
    ok(call(ctx, "post", f"boms/{bom['id']}/activate"))
    draft = ok(call(ctx, "post", "builds", {"item": uid(ctx, "set"), "quantity": "1"}), 201)
    seller = User.objects.create_user("sal@refined.ca", name="Sal")
    OrganisationMember.objects.create(organisation=ctx["org"], user=seller, role="sales")
    client = Client()
    client.force_login(seller)
    assert call(ctx, "get", "boms", client=client).status_code == 200
    assert call(ctx, "get", f"boms/{bom['id']}/max-buildable", client=client).status_code == 200
    assert call(ctx, "post", "boms", {}, client=client).status_code == 403
    assert call(ctx, "post", f"builds/{draft['id']}/post", client=client).status_code == 403
    assert call(ctx, "post", f"builds/{draft['id']}/unbuild", {}, client=client).status_code == 403


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    import yaml

    paths = set(yaml.safe_load(ctx["client"].get("/api/schema/").content)["paths"])
    for route in (
        "/api/v1/o/{org}/inventory/boms",
        "/api/v1/o/{org}/inventory/boms/{public_id}",
        "/api/v1/o/{org}/inventory/boms/{public_id}/activate",
        "/api/v1/o/{org}/inventory/boms/{public_id}/archive",
        "/api/v1/o/{org}/inventory/boms/{public_id}/new-version",
        "/api/v1/o/{org}/inventory/boms/{public_id}/roll-up",
        "/api/v1/o/{org}/inventory/boms/{public_id}/max-buildable",
        "/api/v1/o/{org}/inventory/builds",
        "/api/v1/o/{org}/inventory/builds/{public_id}",
        "/api/v1/o/{org}/inventory/builds/{public_id}/post",
        "/api/v1/o/{org}/inventory/builds/{public_id}/unbuild",
    ):
        assert route in paths, route
    results = run_sweep(urlconf=__name__)
    assert [(r.route, r.problems) for r in results if r.problems] == []
