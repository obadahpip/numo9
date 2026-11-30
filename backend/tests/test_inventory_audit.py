"""H-03-T14 — audit hooks for location changes: creating, editing, re-parenting, making the
default, archiving and reactivating a location are in the audit log with their field diffs and
their own action labels; ``?scope=locations`` lists the locations' history in the audit viewer.
The seeded "Main" location is a platform insert (no event); stock levels are not audited row by
row (the stock movement is the record, H-04)."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from django.utils import translation

from numo9.audit.models import AuditEvent
from numo9.audit.presenter import action_label
from numo9.inventory.locations import (
    archive_location,
    default_location,
    make_default,
    restore_location,
)
from numo9.inventory.models import Location
from numo9.inventory.stock import StockLevelService
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import location, tracked_item
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def events(org: Organisation, object_type: str = "inventory.Location") -> list[AuditEvent]:
    with org_context(org):
        return list(
            AuditEvent.objects.filter(organisation=org, object_type=object_type).order_by("id")
        )


def test_location_changes_are_in_the_audit_log(org: Organisation) -> None:
    main = default_location(org)
    store = location(org, "MTL", "Montréal Store", city="Montréal")
    with org_context(org):
        store.name = "Montréal Store — Ste-Catherine"
        store.save()
        zone = Location(organisation=org, code="MAIN-A", name="Zone A", parent=main)
        zone.save()
        zone.parent = store
        zone.save()
    make_default(store)
    archive_location(main, new_default=store)
    restore_location(main)
    log = events(org)
    assert [(e.object_label.split(" ")[0], e.action) for e in log] == [
        ("MTL", "inventory.location.created"),
        ("MTL", "inventory.location.updated"),
        ("MAIN-A", "inventory.location.created"),
        ("MAIN-A", "inventory.location.updated"),
        ("MAIN", "inventory.location.updated"),  # stops being the default
        ("MTL", "inventory.location.made_default"),
        ("MAIN", "inventory.location.archived"),
        ("MAIN", "inventory.location.reactivated"),
    ]
    assert log[1].changes["name"] == ["Montréal Store", "Montréal Store — Ste-Catherine"]
    assert log[3].changes["parent"][1]["label"] == "MTL Montréal Store — Ste-Catherine"
    assert log[5].changes == {"is_default": [False, True]}
    assert log[6].changes == {"status": ["active", "archived"]}  # depth/archived_at derived


def test_the_seed_and_stock_levels_write_no_events(org: Organisation) -> None:
    main = default_location(org)
    StockLevelService.apply(5, tracked_item(org), main)
    assert events(org) == []
    assert events(org, "inventory.StockLevel") == []


def test_action_labels_are_translated() -> None:
    assert action_label("inventory.location.archived") == "Location archived"
    assert action_label("inventory.location.made_default") == "Made the default location"
    with translation.override("fr-ca"):
        assert action_label("inventory.location.archived") == "Emplacement archivé"


def test_audit_viewer_scope_lists_the_locations(org: Organisation) -> None:
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    main = default_location(org)
    store = location(org, "MTL", "Montréal Store")
    archive_location(store)
    tracked_item(org)  # an item change is not in this scope
    response = client.get(f"/api/v1/o/{org.public_id}/audit/events", {"scope": "locations"})
    assert response.status_code == 200, response.content
    rows: list[dict[str, Any]] = response.json()["results"]
    assert {r["record"]["type"] for r in rows} == {"inventory.Location"}
    archived = next(r for r in rows if r["action"] == "inventory.location.archived")
    assert archived["action_label"] == "Location archived"
    assert archived["record"]["type_label"] == "Location"
    assert main.pk is not None
