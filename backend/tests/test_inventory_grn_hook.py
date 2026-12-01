"""H-04-T06 — goods receipts move stock and post Dr Inventory / Cr GRNI; bills matched to the PO
clear GRNI (Dr GRNI / Cr the bill line's account) up to what was received and billed; reversals
and voids give it back.

Receive 6 of 10 @ 5.00 → stock +6, GRNI 30 (credit); bill the 6 → GRNI 0, Inventory 30.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.accounts import grni_account, inventory_account
from numo9.inventory.locations import default_location
from numo9.inventory.models import GrniClearing, StockLevel, StockMovement
from numo9.orgsettings.service import get_settings
from numo9.purchases.approvals import approve as approve_po
from numo9.purchases.bill_from_po import bill_from_purchase_order
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.purchases.bill_posting import void as void_bill
from numo9.purchases.receipts import receive, reverse_receipt
from numo9.purchases.stock import sink
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill_books
from tests.inventory_books import balance
from tests.inventory_helpers import tracked_item
from tests.purchase_helpers import po

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = bill_books()
    org = books["org"]
    with org_context(org):
        settings = get_settings(org)
        settings.bill_requires_supplier_invoice_no = False
        settings.save()
    books["chair"] = tracked_item(org)
    with org_context(org):
        books["inventory"] = inventory_account(books["chair"])
        books["grni"] = grni_account(org)
        books["main"] = default_location(org)
    return books


def ordered(books: dict[str, Any], qty: str = "10", price: str = "5.00") -> tuple[Any, Any]:
    order = po(books, [(qty, price)])
    with org_context(books["org"]):
        line = order.lines.get()
        line.item = books["chair"]
        line.save()
    order = approve_po(order, books["owner"])
    with org_context(books["org"]):
        line.refresh_from_db()
    return order, line


def on_hand(books: dict[str, Any]) -> Decimal:
    with org_context(books["org"]):
        level = StockLevel.objects.filter(item=books["chair"]).first()
        return Decimal(level.qty_on_hand) if level else Decimal(0)


def test_the_inventory_sink_is_installed() -> None:
    assert type(sink()).__name__ == "InventorySink"


def test_receive_six_of_ten_moves_stock_and_credits_grni(books: dict[str, Any]) -> None:
    order, line = ordered(books)
    result = receive(order, books["owner"], [(line, Decimal("6"))])
    assert on_hand(books) == 6
    assert balance(books["grni"]) == Decimal("-30.00")
    assert balance(books["inventory"]) == Decimal("30.00")
    with org_context(books["org"]):
        [movement] = StockMovement.objects.all()
    assert (movement.type, movement.base_qty, movement.unit_cost) == (
        "receipt",
        Decimal("6"),
        Decimal("5"),
    )
    assert movement.source_id == str(result.receipt.public_id)
    assert movement.location_id == books["main"].pk
    assert movement.journal_entry.source_type == "purchases.goods_receipt"


def test_bill_match_clears_grni_to_the_bill_line_account(books: dict[str, Any]) -> None:
    order, line = ordered(books)
    receive(order, books["owner"], [(line, Decimal("6"))])
    bill = approve_bill(bill_from_purchase_order(order, books["owner"]), books["owner"])
    assert balance(books["grni"]) == Decimal("0.00")
    assert balance(books["inventory"]) == Decimal("30.00")
    assert balance(books["expense"]) == Decimal("0.00")  # debited by the bill, cleared here
    with org_context(books["org"]):
        [clearing] = GrniClearing.objects.all()
    assert (clearing.qty, clearing.amount, clearing.account_id) == (
        Decimal("6"),
        Decimal("30.00"),
        books["expense"].pk,
    )
    # The rest arrives after the bill of 6: GRNI holds the 4 not billed yet.
    receive(order, books["owner"], [(line, Decimal("4"))])
    assert balance(books["grni"]) == Decimal("-20.00")
    void_bill(bill, books["owner"])
    assert balance(books["grni"]) == Decimal("-50.00")  # nothing billed any more
    assert balance(books["expense"]) == Decimal("0.00")
    assert on_hand(books) == 10


def test_bill_before_receipt_is_cleared_when_the_goods_arrive(books: dict[str, Any]) -> None:
    order, line = ordered(books, "10", "12.50")
    draft = bill_from_purchase_order(order, books["owner"])  # nothing received: ordered qty
    with org_context(books["org"]):
        bill_line = draft.lines.get()
        bill_line.quantity = Decimal("4")
        bill_line.save()
    approve_bill(draft, books["owner"], with_variance=True)
    assert balance(books["grni"]) == Decimal("0.00")  # nothing received yet: nothing to clear
    receive(order, books["owner"], [(line, Decimal("6"))])
    # 6 received @ 12.50 = 75.00 to GRNI; the 4 billed (50.00) cleared at once.
    assert balance(books["grni"]) == Decimal("-25.00")
    assert balance(books["inventory"]) == Decimal("75.00")
    assert balance(books["expense"]) == Decimal("0.00")


def test_receipt_reversal_reverses_its_movements(books: dict[str, Any]) -> None:
    order, line = ordered(books)
    result = receive(order, books["owner"], [(line, Decimal("6"))])
    reverse_receipt(result.receipt, books["owner"], "Wrong delivery")
    assert on_hand(books) == 0
    assert balance(books["grni"]) == Decimal("0.00")
    assert balance(books["inventory"]) == Decimal("0.00")
    with org_context(books["org"]):
        original, reversal = StockMovement.objects.order_by("pk")
    assert reversal.reversal_of_id == original.pk and reversal.base_qty == Decimal("-6")


def test_a_lock_date_refuses_the_receipt(books: dict[str, Any]) -> None:
    from numo9.orgsettings.locks import LockedPeriod
    from numo9.orgsettings.models import LockDate

    order, line = ordered(books)
    with org_context(books["org"]):
        LockDate(
            organisation=books["org"], module="ap", level="everyone", date=dt.date(2099, 1, 1)
        ).save()
    with pytest.raises(LockedPeriod):
        receive(order, books["owner"], [(line, Decimal("6"))])
    assert on_hand(books) == 0
