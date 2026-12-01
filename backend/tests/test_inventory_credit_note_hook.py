"""H-04-T10 — credit-note returns: a line marked "return to stock" with a location comes back in
when the credit note is approved — a negative issue at the cost the credited invoice issued it
at, Dr Inventory / Cr COGS. Return 2 → stock +2, COGS reversed at the original cost. Lines not
marked credit money only; returns are set on drafts, for tracked lines, at active locations."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.inventory.costing import using_costing_service
from numo9.inventory.models import InventoryError, StockLevel, StockMovement
from numo9.inventory.sales_hooks import set_returns
from numo9.sales.credit_notes import approve as approve_note
from numo9.tenancy.context import org_context
from tests.credit_note_helpers import credit_note
from tests.inventory_books import balance
from tests.inventory_helpers import location
from tests.test_inventory_invoice_revision_hook import make_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = make_books()  # 100 in at 5.00, invoice of 10 approved (COGS 50)
    books["store"] = location(books["org"], "MTL", "Montréal Store")
    return books


def note_for(books: dict[str, Any], qty: str = "2") -> Any:
    made = credit_note(
        books, [(qty, "20.00", "sales.ON.standard"), ("1", "5.00", "")], invoice=books["invoice"]
    )
    with org_context(books["org"]):
        line = made.lines.order_by("position").first()
        assert line is not None
        line.item = books["chair"]
        line.save()
    return made


def stock(books: dict[str, Any], where: str) -> Decimal:
    with org_context(books["org"]):
        level = StockLevel.objects.filter(item=books["chair"], location=books[where]).first()
        return D(level.qty_on_hand) if level else D(0)


def test_return_two_to_another_location_at_the_original_cost(books: dict[str, Any]) -> None:
    from numo9.inventory.locations import default_location

    with org_context(books["org"]):
        books["main"] = default_location(books["org"])
    note = note_for(books)
    with org_context(books["org"]):
        line = note.lines.order_by("position").first()
        set_returns(note, {line: books["store"]})

    class Dearer:  # the costing service now says 9: the return keeps the invoice's 5.00
        def receipt_cost(self, *args: Any) -> Decimal:
            return D("9")

        def issue_cost(self, *args: Any) -> Decimal:
            return D("9")

    with using_costing_service(Dearer()):
        posted = approve_note(note, books["owner"])
    assert stock(books, "store") == 2 and stock(books, "main") == 90
    with org_context(books["org"]):
        [back] = StockMovement.objects.filter(source_type="sales.credit_note")
    assert (back.type, back.base_qty, back.unit_cost, back.total_cost) == (
        "issue",
        D("2"),
        D("5"),
        D("10.00"),
    )
    assert back.source_id == str(posted.public_id)
    assert balance(books["cogs"]) == D("40.00")  # 50 − 10 reversed at the original cost
    assert balance(books["inventory"], back.journal_entry) == D("10.00")


def test_lines_not_marked_move_no_stock(books: dict[str, Any]) -> None:
    approve_note(note_for(books), books["owner"])
    with org_context(books["org"]):
        assert not StockMovement.objects.filter(source_type="sales.credit_note").exists()


def test_return_rules(books: dict[str, Any]) -> None:
    note = note_for(books)
    with org_context(books["org"]):
        tracked, money = note.lines.order_by("position")
        with pytest.raises(InventoryError) as caught:
            set_returns(note, {money: books["store"]})
        assert caught.value.error_list[0].code == "inventory.return.not_tracked"
        set_returns(note, {tracked: books["store"]})
        set_returns(note, {tracked: None})  # taken off again
    approve_note(note, books["owner"])
    with org_context(books["org"]), pytest.raises(InventoryError) as caught:
        set_returns(note, {tracked: books["store"]})
    assert caught.value.error_list[0].code == "inventory.return.not_draft"


def test_returns_api(books: dict[str, Any]) -> None:
    note = note_for(books)
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{books['org'].public_id}/inventory/credit-notes/{note.public_id}/returns"
    with org_context(books["org"]):
        tracked = note.lines.order_by("position").first()
    body = client.put(
        url,
        {"lines": [{"line": str(tracked.public_id), "location": str(books["store"].public_id)}]},
        content_type="application/json",
    ).json()
    assert body["lines"][0]["location"]["code"] == "MTL"
    assert body["lines"][1] == {
        "line": body["lines"][1]["line"],
        "item": None,
        "tracked": False,
        "location": None,
    }
    assert client.get(url).json() == body
