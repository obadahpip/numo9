"""H-04-T12 — reversal of movements and documents: a reversed adjustment restores on hand and
reverses its journal (C-02 mirror entry linked to the original); a reversed transfer moves the
stock back; reason required; once only; a reversal can't be reversed; the destination must still
hold a transferred stock; the GL lock date applies to the reversal date."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.documents import post_adjustment, post_transfer, reverse_document
from numo9.inventory.models import InventoryError, StockAdjustment, StockMovement
from numo9.inventory.movements import MovementService
from numo9.inventory.stock import InsufficientStock
from numo9.orgsettings.locks import LockedPeriod
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from tests.inventory_books import balance
from tests.test_inventory_documents_posting import DAY, D, adjustment, on_hand, transfer
from tests.test_inventory_documents_posting import books as posting_books

pytestmark = pytest.mark.django_db
books = posting_books  # the same fixture: an Ontario chart, reasons seeded


def test_reversed_adjustment_restores_on_hand(books: dict[str, Any]) -> None:
    post_adjustment(adjustment(books, ("10", "5")), books["owner"])
    damage = post_adjustment(adjustment(books, ("-3", None), reason="damage"), books["owner"])
    assert on_hand(books) == 7
    done = reverse_document(damage, books["owner"], reason="Counted again: not damaged")
    assert isinstance(done, StockAdjustment) and done.reversal_entry is not None
    assert on_hand(books) == 10
    assert (done.status, done.reversal_reason, done.reversed_by) == (
        "reversed",
        "Counted again: not damaged",
        books["owner"],
    )
    assert done.reversal_entry.reversal_of_id == damage.journal_entry_id
    expense = books["reasons"]["damage"].account
    assert balance(expense, damage.journal_entry) == D("15.00")
    assert balance(expense, done.reversal_entry) == D("-15.00")
    assert balance(books["inventory"]) == D("50.00")
    with org_context(books["org"]):
        original = StockMovement.objects.get(source_id=str(damage.public_id), reversal_of=None)
        assert original.reversed_by.base_qty == D("3")
    with pytest.raises(InventoryError) as caught:
        reverse_document(done, books["owner"], reason="again")
    assert caught.value.error_list[0].code == "inventory.document.not_reversible"


def test_reason_required_and_reversals_are_final(books: dict[str, Any]) -> None:
    made = post_adjustment(adjustment(books, ("4", "5")), books["owner"])
    with pytest.raises(InventoryError) as caught:
        reverse_document(made, books["owner"], reason=" ")
    assert caught.value.error_list[0].code == "inventory.movement.reason"
    reverse_document(made, books["owner"], reason="Entered twice")
    with org_context(books["org"]):
        reversal = StockMovement.objects.get(reversal_of__isnull=False)
        with pytest.raises(InventoryError) as caught:
            MovementService.reverse([reversal], date=DAY, reason="undo the undo")
    assert caught.value.error_list[0].code == "inventory.movement.reverse_reversal"


def test_reversed_transfer_moves_the_stock_back(books: dict[str, Any]) -> None:
    post_adjustment(adjustment(books, ("10", "5")), books["owner"])
    moved = post_transfer(transfer(books, "6"), books["owner"])
    reverse_document(moved, books["owner"], reason="Sent to the wrong store")
    assert (on_hand(books), on_hand(books, "store")) == (D(10), D(0))


def test_transfer_reversal_needs_the_stock_at_the_destination(books: dict[str, Any]) -> None:
    post_adjustment(adjustment(books, ("10", "5")), books["owner"])
    moved = post_transfer(transfer(books, "6"), books["owner"])
    post_adjustment(adjustment(books, ("-5", None), reason="damage", where="store"), books["owner"])
    with pytest.raises(InsufficientStock):
        reverse_document(moved, books["owner"], reason="Wrong store")


def test_reversal_date_respects_the_lock(books: dict[str, Any]) -> None:
    made = post_adjustment(adjustment(books, ("4", "5")), books["owner"])
    with org_context(books["org"]):
        LockDate(organisation=books["org"], module="gl", level="everyone", date=DAY).save()
    with pytest.raises(LockedPeriod):
        reverse_document(made, books["owner"], reason="Wrong count")
    later = reverse_document(
        made, books["owner"], reason="Wrong count", date=DAY + dt.timedelta(days=5)
    )
    assert later.reversal_date == DAY + dt.timedelta(days=5)
    assert on_hand(books) == Decimal(0)
