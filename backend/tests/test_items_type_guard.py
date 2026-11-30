"""H-01-T09 — item type-change guard: a tracked item with stock movements can't become untracked
goods or a service (archive it instead); without movements, or the other way round, the type
changes freely. The API answers 409 with the explanatory message (tests/test_items_api.py)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.items import guards
from numo9.items.models import Item, ItemsError, ItemType
from numo9.purchases.approvals import approve
from numo9.purchases.receipts import receive, reverse_receipt
from numo9.tenancy.context import org_context
from tests.purchase_helpers import po, purchase_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = purchase_books()
    with org_context(books["org"]):
        item = Item(organisation=books["org"], code="OAK-1", name="Oak boards", type="tracked")
        item.save()
    order = po(books, [("10", "25.00")], user=books["buyer"])
    with org_context(books["org"]):
        line = order.lines.get()
        line.item = item
        line.save()
    books.update(order=approve(order, books["buyer"]), line=line, item=item)
    return books


def change(books: dict[str, Any], new_type: str) -> Item:
    with org_context(books["org"]):
        item: Item = Item.objects.get(pk=books["item"].pk)
        item.type = new_type
        item.save()
        return item


def test_without_movements_the_type_changes(books: dict[str, Any]) -> None:
    assert change(books, ItemType.SERVICE).type == "service"
    assert change(books, ItemType.TRACKED).is_tracked


def test_tracked_with_movements_is_locked(books: dict[str, Any]) -> None:
    receipt = receive(books["order"], books["clerk"], [(books["line"], Decimal("6"))]).receipt
    for other in (ItemType.UNTRACKED, ItemType.SERVICE):
        with pytest.raises(ItemsError) as refused:
            change(books, other)
        error = refused.value.error_dict["type"][0]
        assert error.code == "inventory.item.type_locked"
        assert str(error.message).startswith("OAK-1 Oak boards has stock movements")
        assert "Archive it instead" in str(error.message)
    # Archiving is the way out; other edits still save.
    with org_context(books["org"]):
        item = Item.objects.get(pk=books["item"].pk)
        item.name = "Oak boards, planed"
        item.archive()
        assert item.is_archived
    # A reversed receipt no longer counts.
    reverse_receipt(receipt, books["owner"], "Returned")
    assert change(books, ItemType.UNTRACKED).type == "untracked"


def test_probes_are_pluggable(books: dict[str, Any]) -> None:
    guards.MOVEMENT_PROBES.append(lambda item: True)
    try:
        with pytest.raises(ItemsError):
            change(books, ItemType.SERVICE)
    finally:
        guards.MOVEMENT_PROBES.pop()
    # untracked → tracked is never refused
    assert change(books, ItemType.SERVICE).type == "service"
    guards.MOVEMENT_PROBES.append(lambda item: True)
    try:
        assert change(books, ItemType.TRACKED).is_tracked
    finally:
        guards.MOVEMENT_PROBES.pop()
