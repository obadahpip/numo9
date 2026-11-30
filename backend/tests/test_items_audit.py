"""H-01-T15 — audit hooks of the items catalog: creating, editing, archiving and reactivating an
item, price changes (base prices, list prices, customer prices — old and new) and supplier-link
changes are in the audit log with their field diffs; ``?scope=items`` lists the catalog's
history in the audit viewer."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.items.models import Item
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.contact_helpers import contact
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    with org_context(org):
        cafe = contact(org, "Maple Café")
        mill = contact(org, "Northern Mill", roles=["supplier"])
    return {
        "org": org,
        "client": client,
        "inv": f"/api/v1/o/{org.public_id}/inventory",
        "contacts": f"/api/v1/o/{org.public_id}/contacts",
        "audit": f"/api/v1/o/{org.public_id}/audit/events",
        "cafe": cafe,
        "mill": mill,
    }


def call(client: Client, method: str, url: str, data: Any = None) -> Any:
    response = getattr(client, method)(url, data or {}, content_type="application/json")
    assert response.status_code in (200, 201, 204), response.content
    return response.json() if response.status_code != 204 else None


def events(org: Organisation, object_type: str) -> list[AuditEvent]:
    with org_context(org):
        return list(
            AuditEvent.objects.filter(organisation=org, object_type=object_type).order_by("id")
        )


def changes(event: AuditEvent) -> dict[str, Any]:
    return dict(event.changes or {})


def test_item_created_edited_archived_reactivated(ctx: dict[str, Any]) -> None:
    c, inv = ctx["client"], ctx["inv"]
    made = call(
        c, "post", f"{inv}/items", {"code": "CH-100", "name": "Oak chair", "sales_price": "150"}
    )
    url = f"{inv}/items/{made['id']}"
    call(c, "patch", url, {"sales_price": "165", "name": "Oak dining chair"})
    call(c, "post", f"{url}/archive")
    call(c, "post", f"{url}/restore")
    log = events(ctx["org"], "items.Item")
    assert [e.action for e in log] == [
        "items.item.created",
        "items.item.updated",
        "items.item.archived",
        "items.item.reactivated",
    ]
    assert all(e.object_id == made["id"] for e in log)
    edited = changes(log[1])
    assert edited["sales_price"] == ["150.0000", "165.0000"]
    assert edited["name"] == ["Oak chair", "Oak dining chair"]
    assert changes(log[2])["status"] == ["active", "archived"]
    assert changes(log[3])["status"] == ["archived", "active"]
    assert log[1].object_label == "CH-100 Oak dining chair"


def test_list_and_customer_price_changes_keep_old_and_new(ctx: dict[str, Any]) -> None:
    c, inv, org = ctx["client"], ctx["inv"], ctx["org"]
    with org_context(org):
        chair = Item(organisation=org, code="CH-100", name="Oak chair")
        chair.save()
    wholesale = call(c, "post", f"{inv}/price-lists", {"name": "Wholesale"})
    entries = f"{inv}/price-lists/{wholesale['id']}/items"
    entry = call(c, "post", entries, {"item": str(chair.public_id), "price": "120"})
    call(c, "patch", f"{entries}/{entry['id']}", {"price": "126"})
    prices = f"{ctx['contacts']}/{ctx['cafe'].public_id}/prices"
    own = call(c, "post", prices, {"item": str(chair.public_id), "price": "105"})
    call(c, "patch", f"{prices}/{own['id']}", {"price": "99.5"})

    list_log = events(org, "items.PriceListItem")
    assert [e.action for e in list_log] == [
        "items.pricelistitem.created",
        "items.pricelistitem.updated",
    ]
    assert changes(list_log[1])["price"] == ["120.0000", "126.0000"]
    assert "CH-100" in list_log[1].object_label and "Wholesale" in list_log[1].object_label
    own_log = events(org, "items.CustomerItemPrice")
    assert changes(own_log[-1])["price"] == ["105.0000", "99.5000"]


def test_supplier_link_changes(ctx: dict[str, Any]) -> None:
    c, inv, org = ctx["client"], ctx["inv"], ctx["org"]
    with org_context(org):
        chair = Item(organisation=org, code="CH-100", name="Oak chair")
        chair.save()
    base = f"{inv}/items/{chair.public_id}/suppliers"
    link = call(c, "post", base, {"supplier": str(ctx["mill"].public_id), "last_cost": "61.5"})
    call(c, "patch", f"{base}/{link['id']}", {"last_cost": "63", "lead_time_days": 7})
    call(c, "delete", f"{base}/{link['id']}")
    log = events(org, "items.ItemSupplier")
    assert [e.action for e in log] == [
        "items.itemsupplier.created",
        "items.itemsupplier.updated",
        "items.itemsupplier.deleted",
    ]
    assert changes(log[1])["last_cost"] == ["61.5000", "63.0000"]
    assert log[0].object_label.startswith("CH-100 Oak chair ← Northern Mill")


def test_audit_viewer_scope_and_labels(ctx: dict[str, Any]) -> None:
    c, inv = ctx["client"], ctx["inv"]
    made = call(c, "post", f"{inv}/items", {"code": "SV-1", "name": "Consult", "type": "service"})
    call(c, "post", f"{inv}/items/{made['id']}/archive")
    call(c, "post", f"{inv}/price-lists", {"name": "Retail"})
    with org_context(ctx["org"]):
        contact(ctx["org"], "Unrelated customer")
    body = call(c, "get", ctx["audit"], {"scope": "items"})
    rows = body["results"]
    assert {r["record"]["type"] for r in rows} == {"items.Item", "items.PriceList"}
    archived = next(r for r in rows if r["action"] == "items.item.archived")
    assert archived["action_label"] == "Item archived"
    assert archived["record"]["type_label"] == "Item"
    status = next(ch for ch in archived["changes"] if ch["field"] == "status")
    assert (status["old"], status["new"]) == ("active", "archived")
