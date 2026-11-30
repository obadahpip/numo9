"""H-01-T14 — items and categories in the global search (A-09): a barcode or SKU typed or
scanned whole returns the item first (exact match), its code ranks like an account code, its
name and category are words; a renamed category re-indexes its items; a tracked item is locked
without the Inventory product; a sales user (items read-only) finds items too."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.items.models import Item
from numo9.search.models import SearchDocument
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.contact_helpers import contact
from tests.entitlement_helpers import package, subscribe
from tests.item_helpers import category

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    fasteners = category(org, "Fasteners")
    with org_context(org):
        for code, name, fields in (
            ("SC-100", "Wood screw 2 in", {"barcode": "0062000123456", "category": fasteners}),
            ("SC-101", "Deck screw", {"sku": "DS-STAINLESS-2", "category": fasteners}),
            ("CH-100", "Oak chair", {"type": "tracked"}),
        ):
            Item(organisation=org, code=code, name=name, **fields).save()
        # A contact whose number looks like the barcode's start: the barcode still wins.
        contact(org, "Barcode Lookalike Ltd", number="00620001")
    return org


def as_role(org: Organisation, role: str) -> Client:
    person = User.objects.create_user(f"{role}@maple.ca", name=role)
    OrganisationMember.objects.create(organisation=org, user=person, role=role)
    client = Client()
    client.force_login(person)
    return client


def records(client: Client, org: Organisation, q: str) -> list[dict[str, Any]]:
    response = client.get(f"/api/v1/o/{org.public_id}/search", {"q": q})
    assert response.status_code == 200, response.content
    return list(response.json()["records"])


def test_barcode_and_sku_exact_match_first(org: Organisation) -> None:
    owner = as_role(org, "owner")
    first = records(owner, org, "0062000123456")[0]
    assert (first["type"], first["title"], first["match"]) == (
        "items.item",
        "Wood screw 2 in",
        "code",
    )
    assert first["url"].startswith(f"/o/{org.public_id}/inventory/items/")
    sku = records(owner, org, "ds-stainless-2")[0]
    assert (sku["title"], sku["match"]) == ("Deck screw", "code")
    coded = records(owner, org, "SC-10")
    assert {r["code"] for r in coded[:2]} == {"SC-100", "SC-101"}
    words = [r["title"] for r in records(owner, org, "screw")]
    assert {"Wood screw 2 in", "Deck screw"} <= set(words)


def test_categories_are_found_and_renames_reindex_items(org: Organisation) -> None:
    owner = as_role(org, "owner")
    found = records(owner, org, "fasteners")
    assert found[0]["type"] == "items.itemcategory"
    assert "inventory/items?category=" in found[0]["url"]
    with org_context(org):
        renamed = Item.objects.get(code="SC-100").category
        renamed.name = "Screws and bolts"
        renamed.save()
        subtitle = SearchDocument.objects.get(title="Wood screw 2 in").subtitle
    assert "Screws and bolts" in subtitle


def test_sales_role_finds_items_and_tracked_items_lock_without_inventory(
    org: Organisation,
) -> None:
    assert records(as_role(org, "sales"), org, "oak chair")[0]["title"] == "Oak chair"
    assert records(as_role(org, "employee"), org, "oak chair") == []


def test_tracked_items_are_locked_without_inventory() -> None:
    fresh = Organisation.objects.create(name="Starter Shop Ltd.")
    subscribe(fresh, package("starter", ["accounting", "tax"]))
    with org_context(fresh):
        Item(organisation=fresh, code="BN-1", name="Pine bench", type="tracked").save()
        Item(organisation=fresh, code="DS-1", name="Deck screw", type="service").save()
    owner = as_role(fresh, "owner")
    bench = records(owner, fresh, "pine bench")[0]
    assert bench["locked"] is True and "package" in bench["reason"]
    screw = records(owner, fresh, "deck screw")[0]
    assert screw["locked"] is False
