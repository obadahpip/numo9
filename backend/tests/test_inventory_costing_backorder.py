"""H-05-T10 — negative-stock (back-order) cost correction on the next receipt.

An issue beyond on hand (back-ordering allowed) takes what is there at its cost and the rest at
the last known cost; the next receipt fills the back-order first and a correction journal posts
the difference (Dr COGS / Cr Inventory when the receipt costs more, the opposite when less), on
the receipt's date, linked to the issue. A receipt smaller than the back-order fills part of it;
a receipt making negative stock positive leaves the rest at its own cost. Moving average and
FIFO."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.inventory.models import ItemCost, StockMovement
from numo9.tenancy.context import org_context
from tests.costing_helpers import D, corrections, effective, move, tied, use_method
from tests.inventory_books import balance, stock_books

pytestmark = pytest.mark.django_db


@pytest.fixture(params=["average", "fifo"])
def books(request: pytest.FixtureRequest) -> dict[str, Any]:
    made = stock_books()
    made["chair"].allow_backorder = True
    made["chair"].save()
    use_method(made, request.param)
    return made


def test_correction_je_posts_the_difference(books: dict[str, Any]) -> None:
    move(books, "3", "5.00")
    issue = move(books, "-5")  # 3 @ 5.00 + 2 back-ordered at the last cost 5.00
    assert issue.total_cost == D("-25.00")
    receipt = move(books, "10", "8.00", day=dt.date(2026, 11, 24))
    [fix] = corrections(books, issue)
    assert fix == D("-6.00")  # 2 × (8.00 − 5.00): the issue cost 6.00 more
    with org_context(books["org"]):
        row = StockMovement.objects.get(adjusts=issue, cost_basis="correction")
        assert (row.type, row.base_qty, row.date) == ("revaluation", 0, receipt.date)
        assert "back-order of 2" in row.description
        entry = row.journal_entry
    assert balance(books["cogs"], entry) == D("6.00")
    assert balance(books["inventory"], entry) == D("-6.00")
    assert effective(issue) == D("-31.00")
    with org_context(books["org"]):
        state = ItemCost.objects.get(item=books["chair"])
    assert (state.quantity, state.value) == (D("8"), D("64.00"))  # 8 left at 8.00
    assert tied(books)


def test_cheaper_receipt_credits_cogs(books: dict[str, Any]) -> None:
    move(books, "1", "10.00")
    issue = move(books, "-3")  # 2 back-ordered at 10.00
    move(books, "5", "7.00")
    assert corrections(books, issue) == [D("6.00")]  # 2 × 3.00 back to inventory
    assert balance(books["cogs"]) == D("24.00")  # 10 + 2 × 7
    assert tied(books)


def test_partial_fill_then_the_rest(books: dict[str, Any]) -> None:
    issue = move(books, "-4")  # nothing on hand, no cost known: back-ordered at 0
    assert issue.total_cost == D("0.00")
    move(books, "1", "6.00")
    move(books, "5", "9.00")
    assert corrections(books, issue) == [D("-6.00"), D("-27.00")]
    assert effective(issue) == D("-33.00")
    with org_context(books["org"]):
        state = ItemCost.objects.get(item=books["chair"])
    assert (state.quantity, state.value, state.backorders) == (D("2"), D("18.00"), [])
    assert tied(books)
