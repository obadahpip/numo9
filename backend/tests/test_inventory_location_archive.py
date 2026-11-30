"""H-03-T07 — archiving a location: only at zero stock, and the default moves first.

Acceptance: archiving a location that holds stock (itself or a location inside it) is refused
with ``LocationHasStock`` — HTTP 409 with a message naming the location, quantity and what to
do; at zero stock the location and everything inside it are archived (audited as "archived");
archiving the default needs the new default, which becomes the one default in the same
transaction; the organisation always keeps exactly one default.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from numo9.audit.models import AuditEvent
from numo9.inventory.locations import (
    archive_location,
    default_location,
    restore_location,
)
from numo9.inventory.models import (
    DefaultLocationNeeded,
    InventoryError,
    Location,
    LocationHasStock,
    LocationStatus,
)
from numo9.inventory.stock import StockLevelService
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import location, tracked_item

pytestmark = pytest.mark.django_db

apply = StockLevelService.apply


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def main(org: Organisation) -> Location:
    return default_location(org)


@pytest.fixture
def store(org: Organisation) -> Location:
    return location(org, "MTL", "Montréal Store")


def status_of(where: Location) -> str:
    return Location._base_manager.get(pk=where.pk).status


def defaults(org: Organisation) -> list[str]:
    return list(
        Location._base_manager.filter(organisation=org, is_default=True).values_list(
            "code", flat=True
        )
    )


# ---- acceptance: archive with stock → 409 -------------------------------------------------------


def test_archiving_a_location_with_stock_is_refused_with_409(
    org: Organisation, main: Location, store: Location
) -> None:
    apply(Decimal("1200"), tracked_item(org, "CH-100"), store)
    apply(12, tracked_item(org, "TB-220"), store)
    with pytest.raises(LocationHasStock) as caught:
        archive_location(store)
    assert caught.value.code == "inventory.location.has_stock"
    assert caught.value.message == (
        "Montréal Store (MTL) holds 1,212 units of 2 items, so it can't be archived yet. "
        "Transfer the stock to another location or adjust it to zero, then archive it."
    )
    response = caught.value.as_response()
    assert response.status_code == 409
    assert response.data["code"] == "inventory.location.has_stock"
    assert response.data["detail"].startswith("Montréal Store (MTL) holds 1,212 units")
    assert status_of(store) == LocationStatus.ACTIVE


def test_stock_inside_the_location_blocks_it_too(
    org: Organisation, main: Location, store: Location
) -> None:
    back_room = location(org, "MTL-BR", "Back room", parent=store)
    apply(3, tracked_item(org), back_room)
    with pytest.raises(LocationHasStock) as caught:
        archive_location(store)
    assert "Back room (MTL-BR) holds 3 units of 1 items" in caught.value.message
    assert status_of(store) == status_of(back_room) == LocationStatus.ACTIVE  # nothing archived


def test_back_ordered_stock_blocks_archiving(
    org: Organisation, main: Location, store: Location
) -> None:
    apply(-2, tracked_item(org, allow_backorder=True), store)
    with pytest.raises(LocationHasStock) as caught:
        archive_location(store)
    assert "some of it back-ordered (below zero)" in caught.value.message


def test_the_model_refuses_a_direct_archive_with_stock(
    org: Organisation, main: Location, store: Location
) -> None:
    apply(1, tracked_item(org), store)
    with org_context(org), pytest.raises(LocationHasStock):
        store.status = LocationStatus.ARCHIVED
        store.save()


# ---- archive at zero stock ----------------------------------------------------------------------


def test_a_location_at_zero_stock_is_archived_with_everything_inside(
    org: Organisation, main: Location, store: Location
) -> None:
    back_room = location(org, "MTL-BR", "Back room", parent=store)
    shelf = location(org, "MTL-BR-1", "Shelf 1", parent=back_room)
    chair = tracked_item(org)
    apply(2, chair, shelf)
    apply(-2, chair, shelf)  # zero again: a row at zero doesn't block
    archived = archive_location(store)
    assert archived.status == LocationStatus.ARCHIVED and archived.archived_at is not None
    assert {status_of(back_room), status_of(shelf)} == {LocationStatus.ARCHIVED}
    with org_context(org):
        actions = list(
            AuditEvent.objects.filter(object_type="inventory.Location")
            .order_by("created_at", "id")
            .values_list("object_label", "action")
        )
    archived_labels = [label for label, action in actions if action.endswith(".archived")]
    assert archived_labels == ["MTL-BR-1 Shelf 1", "MTL-BR Back room", "MTL Montréal Store"]
    assert archive_location(store).status == LocationStatus.ARCHIVED  # again: nothing to do


def test_an_archived_location_takes_no_new_stock_and_can_be_restored(
    org: Organisation, main: Location, store: Location
) -> None:
    archive_location(store)
    with pytest.raises(InventoryError) as caught:
        apply(1, tracked_item(org), store)
    assert caught.value.code == "inventory.stock.location_archived"
    assert restore_location(store).status == LocationStatus.ACTIVE


def test_a_parent_with_an_active_location_inside_cannot_be_archived_on_its_own(
    org: Organisation, main: Location, store: Location
) -> None:
    location(org, "MTL-BR", "Back room", parent=store)
    with org_context(org), pytest.raises(InventoryError) as caught:
        store.status = LocationStatus.ARCHIVED
        store.save()
    assert caught.value.error_dict["status"][0].code == "inventory.location.active_inside"


# ---- default reassignment -----------------------------------------------------------------------


def test_archiving_the_default_needs_the_new_default(
    org: Organisation, main: Location, store: Location
) -> None:
    with pytest.raises(DefaultLocationNeeded) as caught:
        archive_location(main)
    assert caught.value.code == "inventory.location.default_needed"
    assert caught.value.as_response().status_code == 409
    assert "Choose the new default location before archiving it" in caught.value.message
    archive_location(main, new_default=store)
    assert status_of(main) == LocationStatus.ARCHIVED
    assert defaults(org) == ["MTL"]


def test_the_default_inside_an_archived_location_moves_too(
    org: Organisation, main: Location, store: Location
) -> None:
    from numo9.inventory.locations import make_default

    back_room = location(org, "MTL-BR", "Back room", parent=store)
    make_default(back_room)
    with pytest.raises(DefaultLocationNeeded):
        archive_location(store)
    archive_location(store, new_default=main)
    assert defaults(org) == ["MAIN"]


def test_the_new_default_must_be_active_and_outside_the_archived_location(
    org: Organisation, main: Location, store: Location
) -> None:
    zone = location(org, "MAIN-A", "Zone A", parent=main)
    van = location(org, "VAN2", "Van 2", status=LocationStatus.ARCHIVED)
    for bad in (zone, van):
        with pytest.raises(DefaultLocationNeeded) as caught:
            archive_location(main, new_default=bad)
        assert caught.value.code == "inventory.location.default_invalid"
    assert defaults(org) == ["MAIN"] and status_of(main) == LocationStatus.ACTIVE


def test_the_only_active_location_cannot_be_archived(org: Organisation, main: Location) -> None:
    with pytest.raises(DefaultLocationNeeded) as caught:
        archive_location(main)
    assert "there is no other active location" in caught.value.message
    assert defaults(org) == ["MAIN"]


def test_a_refused_archive_leaves_the_default_where_it_was(
    org: Organisation, main: Location, store: Location
) -> None:
    apply(1, tracked_item(org), main)
    with pytest.raises(LocationHasStock):
        archive_location(main, new_default=store)
    assert defaults(org) == ["MAIN"]
