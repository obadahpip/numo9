"""H-06-T02 — item field ``tracking_mode`` (none / batch / serial) and its change guard.

Acceptance: changing the tracking mode of an item with stock movements answers 409
``inventory.item.tracking_locked`` with the reason; before any movement it changes freely; only
tracked stock is batch- or serial-tracked (model rule and database check).
"""

from __future__ import annotations

from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.test import Client

from numo9.items.guards import tracking_lock
from numo9.items.models import Item, ItemsError, ItemType, TrackingMode
from numo9.tenancy.context import org_context
from tests.costing_helpers import move
from tests.inventory_books import stock_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = stock_books()
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["url"] = f"/api/v1/o/{books['org'].public_id}/inventory/items/{books['chair'].public_id}"
    return books


def patch(books: dict[str, Any], body: dict[str, Any]) -> Any:
    return books["client"].patch(books["url"], body, content_type="application/json")


def test_new_items_are_not_batch_or_serial_tracked(books: dict[str, Any]) -> None:
    assert books["chair"].tracking_mode == TrackingMode.NONE
    answer = books["client"].get(books["url"])
    assert answer.status_code == 200
    assert answer.json()["tracking_mode"] == "none"
    assert answer.json()["tracking_locked"] is None


def test_mode_changes_freely_before_any_movement(books: dict[str, Any]) -> None:
    answer = patch(books, {"tracking_mode": "serial"})
    assert answer.status_code == 200, answer.json()
    assert answer.json()["tracking_mode"] == "serial"
    answer = patch(books, {"tracking_mode": "batch"})
    assert answer.status_code == 200, answer.json()
    with org_context(books["org"]):
        assert Item.objects.get(pk=books["chair"].pk).tracking_mode == "batch"


def test_change_after_a_movement_is_a_409(books: dict[str, Any]) -> None:
    move(books, "5", "5.00")
    with org_context(books["org"]):
        chair = Item.objects.get(pk=books["chair"].pk)
    assert tracking_lock(chair) is not None
    answer = patch(books, {"tracking_mode": "serial"})
    assert answer.status_code == 409, answer.json()
    body = answer.json()
    assert (body["code"], body["field"]) == ("inventory.item.tracking_locked", "tracking_mode")
    assert "CH-100 Oak dining chair has stock movements" in body["detail"]
    # Nothing changed; other fields still save and the item says why tracking is locked.
    other = patch(books, {"name": "Oak chair", "tracking_mode": "none"})
    assert other.status_code == 200, other.json()
    assert other.json()["tracking_mode"] == "none"
    assert "can't change" in other.json()["tracking_locked"]
    with org_context(books["org"]), pytest.raises(ItemsError) as refused:
        chair = Item.objects.get(pk=books["chair"].pk)
        chair.tracking_mode = TrackingMode.BATCH
        chair.save()
    assert refused.value.error_dict["tracking_mode"][0].code == "inventory.item.tracking_locked"


def test_only_tracked_stock_is_batch_or_serial_tracked(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        glue = Item(organisation=org, code="GL-1", name="Glue", type=ItemType.UNTRACKED)
        glue.save()
        glue.tracking_mode = TrackingMode.BATCH
        with pytest.raises(ItemsError) as refused:
            glue.save()
        assert refused.value.error_dict["tracking_mode"][0].code == (
            "inventory.item.tracking_untracked"
        )
        with transaction.atomic(), pytest.raises(IntegrityError):
            Item._base_manager.filter(pk=glue.pk).update(tracking_mode="serial")
        with transaction.atomic(), pytest.raises(IntegrityError):
            Item._base_manager.filter(pk=books["chair"].pk).update(tracking_mode="bogus")
