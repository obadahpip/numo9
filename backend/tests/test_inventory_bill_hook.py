"""H-04-T07 — a bill without a purchase order: its tracked lines are receipts (stock in at the
line's cost per base unit) and post Dr Inventory instead of the expense (the bill debits the line
account; the receipt moves it to Inventory); untracked lines are untouched; voiding the bill
reverses the receipts. A bill for 5 units posts to Inventory."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.accounts import inventory_account
from numo9.inventory.models import StockLevel, StockMovement
from numo9.purchases.bill_posting import approve, void
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill, bill_books
from tests.inventory_books import balance
from tests.inventory_helpers import box_of, tracked_item

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = bill_books()
    books["chair"] = tracked_item(books["org"])
    with org_context(books["org"]):
        books["inventory"] = inventory_account(books["chair"])
    return books


def with_item(books: dict[str, Any], draft: Any, item: Any, unit: Any = None) -> Any:
    with org_context(books["org"]):
        line = draft.lines.order_by("position").first()
        line.item = item
        if unit is not None:
            line.entered_unit = unit
        line.save()
        from numo9.purchases.bills import recalculate

        return recalculate(draft)


def on_hand(books: dict[str, Any], item: Any) -> Decimal:
    with org_context(books["org"]):
        level = StockLevel.objects.filter(item=item).first()
        return Decimal(level.qty_on_hand) if level else Decimal(0)


def test_bill_for_five_units_posts_to_inventory(books: dict[str, Any]) -> None:
    draft = with_item(
        books,
        bill(books, [("5", "8.00"), ("1", "15.00")], supplier_invoice_no="V-1"),
        books["chair"],
    )
    posted = approve(draft, books["owner"])
    assert on_hand(books, books["chair"]) == 5
    assert balance(books["inventory"]) == Decimal("40.00")
    assert balance(books["expense"]) == Decimal("15.00")  # only the untracked line stays
    with org_context(books["org"]):
        [movement] = StockMovement.objects.all()
    assert (movement.type, movement.base_qty, movement.unit_cost, movement.source_type) == (
        "receipt",
        Decimal("5"),
        Decimal("8"),
        "purchases.bill",
    )
    assert movement.source_id == str(posted.public_id)
    void(posted, books["owner"])
    assert on_hand(books, books["chair"]) == 0
    assert balance(books["inventory"]) == Decimal("0.00")
    with org_context(books["org"]):
        assert StockMovement.objects.filter(reversal_of=movement).count() == 1


def test_bill_in_boxes_receives_base_units(books: dict[str, Any]) -> None:
    screws = tracked_item(books["org"], "SC-12", name="Wood screws")
    box = box_of(books["org"], screws)
    draft = with_item(books, bill(books, [("2", "6.00")], supplier_invoice_no="V-2"), screws, box)
    approve(draft, books["owner"])
    assert on_hand(books, screws) == 24
    with org_context(books["org"]):
        movement = StockMovement.objects.get(item=screws)
    assert (movement.unit_cost, movement.total_cost) == (Decimal("0.5"), Decimal("12.00"))


def test_untracked_bills_move_no_stock(books: dict[str, Any]) -> None:
    approve(bill(books, [("3", "10.00")], supplier_invoice_no="V-3"), books["owner"])
    with org_context(books["org"]):
        assert not StockMovement.objects.exists()
    assert balance(books["inventory"]) == Decimal("0.00")
