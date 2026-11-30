"""H-03-T08 — locations, stock levels and stock card APIs: the location tree with stock summary,
create / edit / re-parent, archive refused with stock (409 naming the quantity) and with the
default (409 asking for the new default), make default; the on-hand pivot now and as at a date;
the stock card's opening, running quantity, closing and drill links; everything scoped to the
organisation (tenant sweep over the inventory routes)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.inventory.models import MovementType, StockMovement
from numo9.inventory.stock import StockLevelService
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import run_sweep
from tests.inventory_helpers import location, tracked_item
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db

#: The inventory routes alone, for the tenant sweep below.
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]
NOV = {day: dt.date(2026, 11, day) for day in range(1, 31)}


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    main = location(org, "MAIN", "Main Warehouse", is_default=True)
    return {
        "org": org,
        "client": client,
        "who": who,
        "inv": f"/api/v1/o/{org.public_id}/inventory",
        "main": main,
        "bin": location(org, "MAIN-A-01", "Bin A-01", parent=main),
        "store": location(org, "MTL", "Montréal Store"),
        "chair": tracked_item(org),
        "table": tracked_item(org, "TB-200", name="Maple table", sku="TB-200-M"),
    }


def call(client: Client, method: str, url: str, data: Any = None) -> Any:
    return getattr(client, method)(url, data or {}, content_type="application/json")


def ok(response: Any, code: int = 200) -> Any:
    assert response.status_code == code, response.content
    return response.json()


def move(ctx: dict[str, Any], item: str, where: str, day: int, qty: str, cost: str = "5") -> Any:
    org = ctx["org"]
    with org_context(org):
        StockLevelService.apply(Decimal(qty), ctx[item], ctx[where])
        made = StockMovement(
            organisation=org,
            item=ctx[item],
            location=ctx[where],
            date=NOV[day],
            type=MovementType.RECEIPT if Decimal(qty) > 0 else MovementType.ISSUE,
            base_qty=Decimal(qty),
            unit_cost=Decimal(cost),
            total_cost=(Decimal(qty) * Decimal(cost)).quantize(Decimal("0.01")),
        )
        made.save()
        return made


def test_location_tree_with_stock_summary(ctx: dict[str, Any]) -> None:
    move(ctx, "chair", "bin", 2, "6")
    move(ctx, "table", "bin", 2, "2")
    body = ok(ctx["client"].get(f"{ctx['inv']}/locations"))
    assert [row["code"] for row in body["results"]] == ["MAIN", "MAIN-A-01", "MTL"]
    bin_row = body["results"][1]
    assert bin_row["parent"] == str(ctx["main"].public_id)
    assert (bin_row["on_hand"], bin_row["items_in_stock"], bin_row["depth"]) == ("8", 2, 2)
    assert bin_row["path"] == "Main Warehouse › Bin A-01"
    assert body["results"][0]["is_default"] is True
    assert body["counts"] == {"active": 3, "archived": 0}
    found = ok(ctx["client"].get(f"{ctx['inv']}/locations", {"q": "montr"}))
    assert [row["code"] for row in found["results"]] == ["MTL"]


def test_create_edit_and_reparent(ctx: dict[str, Any]) -> None:
    made = ok(
        call(
            ctx["client"],
            "post",
            f"{ctx['inv']}/locations",
            {"code": "MAIN-B", "name": "Zone B", "parent": str(ctx["main"].public_id)},
        ),
        201,
    )
    assert made["depth"] == 2
    url = f"{ctx['inv']}/locations/{made['id']}"
    moved = ok(call(ctx["client"], "patch", url, {"parent": str(ctx["store"].public_id)}))
    assert moved["path"] == "Montréal Store › Zone B"
    top = ok(call(ctx["client"], "patch", url, {"parent": None, "name": "Overflow"}))
    assert (top["depth"], top["name"]) == (1, "Overflow")
    taken = call(ctx["client"], "post", f"{ctx['inv']}/locations", {"code": "main", "name": "X"})
    assert taken.status_code == 400
    assert taken.json()["code"][0].startswith("The code main is already used")


def test_archive_refused_with_stock_and_default_needed(ctx: dict[str, Any]) -> None:
    move(ctx, "chair", "store", 2, "6")
    held = call(ctx["client"], "post", f"{ctx['inv']}/locations/{ctx['store'].public_id}/archive")
    assert held.status_code == 409
    assert held.json()["code"] == "inventory.location.has_stock"
    assert "6 units" in held.json()["detail"]
    default = call(ctx["client"], "post", f"{ctx['inv']}/locations/{ctx['main'].public_id}/archive")
    assert (default.status_code, default.json()["code"]) == (
        409,
        "inventory.location.default_needed",
    )
    other = location(ctx["org"], "TOR", "Toronto")
    archived = ok(
        call(
            ctx["client"],
            "post",
            f"{ctx['inv']}/locations/{ctx['main'].public_id}/archive",
            {"new_default": str(other.public_id)},
        )
    )
    assert archived["status"] == "archived"
    rows = ok(ctx["client"].get(f"{ctx['inv']}/locations", {"status": "all"}))["results"]
    assert {r["code"]: r["is_default"] for r in rows}["TOR"] is True
    restored = ok(
        call(ctx["client"], "post", f"{ctx['inv']}/locations/{ctx['main'].public_id}/restore")
    )
    assert restored["status"] == "active"
    made = ok(
        call(ctx["client"], "post", f"{ctx['inv']}/locations/{ctx['main'].public_id}/make-default")
    )
    assert made["is_default"] is True


def test_stock_levels_now_and_as_at(ctx: dict[str, Any]) -> None:
    move(ctx, "chair", "main", 2, "10")
    move(ctx, "chair", "main", 12, "-4")
    move(ctx, "chair", "bin", 3, "3")
    move(ctx, "table", "store", 4, "2")
    body = ok(ctx["client"].get(f"{ctx['inv']}/stock-levels"))
    assert [loc["code"] for loc in body["locations"]] == ["MAIN", "MAIN-A-01", "MTL"]
    rows = {(r["item"], r["location"]): r["qty_on_hand"] for r in body["results"]}
    chair, table = str(ctx["chair"].public_id), str(ctx["table"].public_id)
    assert rows == {
        (chair, str(ctx["main"].public_id)): "6",
        (chair, str(ctx["bin"].public_id)): "3",
        (table, str(ctx["store"].public_id)): "2",
    }
    assert {i["code"] for i in body["items"]} == {"CH-100", "TB-200"}
    then = ok(ctx["client"].get(f"{ctx['inv']}/stock-levels", {"as_at": "2026-11-10"}))
    assert {(r["item"], r["location"]): r["qty_on_hand"] for r in then["results"]}[
        (chair, str(ctx["main"].public_id))
    ] == "10"
    assert then["as_at"] == "2026-11-10"
    scoped = ok(
        ctx["client"].get(
            f"{ctx['inv']}/stock-levels", {"location": str(ctx["main"].public_id), "q": "CH-"}
        )
    )
    assert [loc["code"] for loc in scoped["locations"]] == ["MAIN", "MAIN-A-01"]
    assert len(scoped["results"]) == 2
    only = ok(
        ctx["client"].get(
            f"{ctx['inv']}/stock-levels",
            {"location": str(ctx["main"].public_id), "include_inside": "0"},
        )
    )
    assert [loc["code"] for loc in only["locations"]] == ["MAIN"]
    bad = ctx["client"].get(f"{ctx['inv']}/stock-levels", {"as_at": "30/11/2026"})
    assert bad.status_code == 400


def test_stock_card_running_quantity_and_drill(ctx: dict[str, Any]) -> None:
    move(ctx, "chair", "main", 2, "10")
    move(ctx, "chair", "bin", 3, "5")
    move(ctx, "chair", "main", 12, "-4")
    move(ctx, "chair", "main", 20, "2")
    url = f"{ctx['inv']}/items/{ctx['chair'].public_id}/stock-card"
    body = ok(ctx["client"].get(url))
    assert [r["running"] for r in body["results"]] == ["10", "15", "11", "13"]
    assert (body["opening"], body["closing"]) == ("0", "13")
    assert body["tiles"] == {"on_hand": "13", "reserved": "0", "available": "13", "on_order": "0"}
    issue = body["results"][2]
    assert (issue["qty_out"], issue["qty_in"], issue["type"]) == ("4", None, "issue")
    assert issue["total_cost"] == "-20.00"
    window = ok(
        ctx["client"].get(
            url,
            {
                "from": "2026-11-10",
                "to": "2026-11-15",
                "location": str(ctx["main"].public_id),
                "include_inside": "false",
            },
        )
    )
    assert (window["opening"], window["closing"]) == ("10", "6")
    assert [r["running"] for r in window["results"]] == ["6"]
    issues = ok(ctx["client"].get(url, {"type": "issue"}))
    assert [r["running"] for r in issues["results"]] == ["11"]  # running counts every movement
    assert ctx["client"].get(url, {"from": "2026-11-20", "to": "2026-11-01"}).status_code == 400


def test_sales_people_read_but_cannot_change(ctx: dict[str, Any]) -> None:
    from numo9.accounts.models import User
    from numo9.tenancy.models import OrganisationMember

    seller = User.objects.create_user("sal@refined.ca", name="Sal Sales")
    OrganisationMember.objects.create(organisation=ctx["org"], user=seller, role="sales")
    employee = User.objects.create_user("em@refined.ca", name="Em Ployee")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    client = Client()
    client.force_login(seller)
    assert client.get(f"{ctx['inv']}/locations").status_code == 200
    refused = call(client, "post", f"{ctx['inv']}/locations", {"code": "X1", "name": "X"})
    assert refused.status_code == 403
    client.force_login(employee)
    assert client.get(f"{ctx['inv']}/stock-levels").status_code == 403


def test_tenant_sweep_over_the_inventory_routes() -> None:
    results = run_sweep(urlconf=__name__)
    assert len(results) >= 7
    problems = [(r.route, r.problems) for r in results if r.problems]
    assert problems == []


def test_openapi_lists_the_stock_routes(ctx: dict[str, Any]) -> None:
    import yaml

    schema = yaml.safe_load(ctx["client"].get("/api/schema/").content)
    paths = set(schema["paths"])
    for route in (
        "/api/v1/o/{org}/inventory/locations",
        "/api/v1/o/{org}/inventory/locations/{public_id}/archive",
        "/api/v1/o/{org}/inventory/stock-levels",
        "/api/v1/o/{org}/inventory/items/{public_id}/stock-card",
    ):
        assert route in paths, route
