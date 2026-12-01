"""H-02-T15 — acceptance of units of measure (Project_Phases.md, gap-18): receiving 2 boxes of 12
adds 24 to on hand. A tracked item held in "each" with 1 box = 12 ea; a purchase order line of
2 box at 60.00 / box; the goods receipt of the 2 boxes moves +24 ea into the default location at
5.00 per each (60.00 ÷ 12) and posts Dr Inventory 120.00 / Cr GRNI 120.00."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.accounts import grni_account, inventory_account
from numo9.inventory.models import StockLevel, StockMovement
from numo9.purchases.approvals import approve as approve_po
from numo9.purchases.receipts import receive
from numo9.tenancy.context import org_context
from tests.inventory_books import balance
from tests.inventory_helpers import box_of, tracked_item
from tests.purchase_helpers import po, purchase_books

pytestmark = [pytest.mark.django_db, pytest.mark.gap("gap-18")]


@pytest.fixture
def books() -> dict[str, Any]:
    books = purchase_books()
    books["screws"] = tracked_item(books["org"], "SC-12", name="Wood screws")
    books["box"] = box_of(books["org"], books["screws"], "12")
    return books


def test_receive_two_boxes_of_twelve_adds_twenty_four(books: dict[str, Any]) -> None:
    order = po(books, [("2", "60.00")])
    with org_context(books["org"]):
        line = order.lines.get()
        line.item = books["screws"]
        line.entered_unit = books["box"]
        line.save()
        assert line.base_qty == Decimal("24")
    order = approve_po(order, books["owner"])
    receive(order, books["clerk"], [(line, Decimal("2"))])
    with org_context(books["org"]):
        level = StockLevel.objects.get(item=books["screws"])
        movement = StockMovement.objects.get(item=books["screws"])
        inventory, grni = inventory_account(books["screws"]), grni_account(books["org"])
    assert level.qty_on_hand == Decimal("24")
    assert (movement.base_qty, movement.unit_cost, movement.total_cost) == (
        Decimal("24"),
        Decimal("5"),
        Decimal("120.00"),
    )
    assert (balance(inventory), balance(grni)) == (Decimal("120.00"), Decimal("-120.00"))
