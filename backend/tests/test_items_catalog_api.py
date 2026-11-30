"""H-01-T11 — category, supplier-link, price-list and customer-price APIs: CRUD works with the
models' rules (moves take the subtree, one preferred supplier, one default list, no overlapping
prices, one list per customer); everything is scoped to its organisation (tenant sweep over the
items routes)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.items.models import Item
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import run_sweep
from tests.contact_helpers import contact
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db

#: The items routes alone, for the tenant sweep below.
urlpatterns = [path("api/v1/", include("numo9.items.urls"))]


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    with org_context(org):
        chair = Item(organisation=org, code="CH-100", name="Oak chair", sales_price=Decimal("150"))
        chair.save()
        cafe = contact(org, "Maple Café")
        mill = contact(org, "Northern Mill", roles=["supplier"])
        mill2 = contact(org, "Pine Supply", roles=["supplier"])
    return {
        "org": org,
        "client": client,
        "inv": f"/api/v1/o/{org.public_id}/inventory",
        "contacts": f"/api/v1/o/{org.public_id}/contacts",
        "chair": chair,
        "cafe": cafe,
        "mill": mill,
        "mill2": mill2,
    }


def call(client: Client, method: str, url: str, data: Any = None) -> Any:
    return getattr(client, method)(url, data or {}, content_type="application/json")


def ok(response: Any, code: int = 200) -> Any:
    assert response.status_code == code, response.content
    return response.json() if code != 204 else None


def test_categories_tree_move_and_delete(ctx: dict[str, Any]) -> None:
    c, inv = ctx["client"], ctx["inv"]
    hardware = ok(call(c, "post", f"{inv}/categories", {"name": "Hardware"}), 201)
    fasteners = ok(
        call(c, "post", f"{inv}/categories", {"name": "Fasteners", "parent": hardware["id"]}), 201
    )
    garden = ok(call(c, "post", f"{inv}/categories", {"name": "Garden"}), 201)
    tree = ok(c.get(f"{inv}/categories"))["results"]
    assert [(r["full_name"], r["depth"]) for r in tree] == [
        ("Garden", 1),
        ("Hardware", 1),
        ("Hardware › Fasteners", 2),
    ]
    moved = ok(call(c, "patch", f"{inv}/categories/{hardware['id']}", {"parent": garden["id"]}))
    assert moved["full_name"] == "Garden › Hardware"
    assert ok(c.get(f"{inv}/categories/{fasteners['id']}"))["depth"] == 3
    into_itself = call(c, "patch", f"{inv}/categories/{garden['id']}", {"parent": fasteners["id"]})
    assert into_itself.status_code == 400
    # In use: refused; empty: deleted.
    refused = call(c, "delete", f"{inv}/categories/{garden['id']}")
    assert refused.status_code == 400
    ok(call(c, "delete", f"{inv}/categories/{fasteners['id']}"), 204)
    assert len(ok(c.get(f"{inv}/categories"))["results"]) == 2


def test_item_suppliers_one_preferred(ctx: dict[str, Any]) -> None:
    c, inv, chair = ctx["client"], ctx["inv"], ctx["chair"]
    base = f"{inv}/items/{chair.public_id}/suppliers"
    first = ok(
        call(
            c,
            "post",
            base,
            {"supplier": str(ctx["mill"].public_id), "last_cost": "61.5", "preferred": True},
        ),
        201,
    )
    assert (first["preferred"], first["currency"], first["last_cost"]) == (True, "CAD", "61.5000")
    second = ok(call(c, "post", base, {"supplier": str(ctx["mill2"].public_id)}), 201)
    made = ok(call(c, "patch", f"{base}/{second['id']}", {"preferred": True}))
    assert made["preferred"] is True
    listed = ok(c.get(base))["results"]
    assert [(r["supplier"]["name"], r["preferred"]) for r in listed] == [
        ("Pine Supply", True),
        ("Northern Mill", False),
    ]
    not_supplier = call(c, "post", base, {"supplier": str(ctx["cafe"].public_id)})
    assert not_supplier.json()["supplier"][0].startswith("Maple Café isn't a supplier")
    ok(call(c, "delete", f"{base}/{first['id']}"), 204)
    assert len(ok(c.get(base))["results"]) == 1


def test_price_lists_entries_and_customer_prices(ctx: dict[str, Any]) -> None:
    c, inv, chair, cafe = ctx["client"], ctx["inv"], ctx["chair"], ctx["cafe"]
    base = ok(call(c, "post", f"{inv}/price-lists", {"name": "Base", "is_default": True}), 201)
    wholesale = ok(call(c, "post", f"{inv}/price-lists", {"name": "Wholesale"}), 201)
    made = ok(call(c, "patch", f"{inv}/price-lists/{wholesale['id']}", {"is_default": True}))
    assert made["is_default"] is True
    assert ok(c.get(f"{inv}/price-lists/{base['id']}"))["is_default"] is False
    entries = f"{inv}/price-lists/{wholesale['id']}/items"
    item = str(chair.public_id)
    ok(call(c, "post", entries, {"item": item, "price": "120", "valid_from": "2027-01-01"}), 201)
    ok(call(c, "post", entries, {"item": item, "price": "110", "min_qty": "10"}), 201)
    overlap = call(c, "post", entries, {"item": item, "price": "99", "valid_from": "2027-06-01"})
    assert overlap.status_code == 400 and "already has a price" in overlap.json()["valid_from"][0]
    listed = ok(c.get(entries, {"item": item}))["results"]
    assert [(r["min_qty"], r["price"]) for r in listed] == [("1", "120.0000"), ("10", "110.0000")]
    changed = ok(call(c, "patch", f"{entries}/{listed[0]['id']}", {"price": "125"}))
    assert changed["price"] == "125.0000"
    assert ok(c.get(f"{inv}/price-lists"))["results"][0]["item_count"] == 1
    assert call(c, "post", entries, {"price": "1"}).json() == {"item": ["Choose the item."]}

    # A customer's list and own prices.
    prices = f"{ctx['contacts']}/{cafe.public_id}/prices"
    assigned = ok(
        call(c, "put", f"{ctx['contacts']}/{cafe.public_id}/price-list", {"price_list": base["id"]})
    )
    assert assigned["price_list"]["name"] == "Base"
    ok(
        call(
            c,
            "put",
            f"{ctx['contacts']}/{cafe.public_id}/price-list",
            {"price_list": wholesale["id"]},
        )
    )
    own = ok(call(c, "post", prices, {"item": item, "price": "105"}), 201)
    assert own["currency"] == "CAD"
    body = ok(c.get(prices))
    assert body["price_list"]["name"] == "Wholesale"
    assert [p["price"] for p in body["results"]] == ["105.0000"]
    # A list customers buy from can't be deleted; once cleared it can.
    assert call(c, "delete", f"{inv}/price-lists/{wholesale['id']}").status_code == 400
    ok(call(c, "put", f"{ctx['contacts']}/{cafe.public_id}/price-list", {"price_list": None}))
    assert ok(c.get(prices))["price_list"] is None
    ok(call(c, "delete", f"{inv}/price-lists/{wholesale['id']}"), 204)
    ok(call(c, "delete", f"{prices}/{own['id']}"), 204)
    assert ok(c.get(prices))["results"] == []


@pytest.mark.tenant_isolation
def test_tenant_sweep_over_the_items_routes() -> None:
    results = run_sweep(urlconf=__name__)
    assert len(results) >= 13
    problems = [(r.route, r.problems) for r in results if r.problems]
    assert problems == []
