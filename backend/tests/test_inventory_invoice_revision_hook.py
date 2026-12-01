"""H-04-T09 — invoice revisions (D-03b) and stock: saving a revision reverses the superseded
revision's movements and COGS (on that journal's date) and issues the current revision's, in the
same transaction. 10 → 8 leaves a net issue of 8 and COGS for 8; a void gives the stock back.
Property: after any sequence of revisions, stock issued = the current revision's quantity and
COGS = that quantity × cost."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.inventory.accounts import cogs_account, grni_account, inventory_account
from numo9.inventory.locations import default_location
from numo9.inventory.models import MovementType, StockLevel, StockMovement
from numo9.inventory.movements import MovementLine, MovementService
from numo9.sales.posting import approve, void
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tenancy.context import org_context
from tests.inventory_books import balance
from tests.inventory_helpers import tracked_item
from tests.journal_helpers import people
from tests.sales_helpers import DAY, draft, sales_books

pytestmark = pytest.mark.django_db
D = Decimal


def make_books() -> dict[str, Any]:
    books = sales_books()
    books.update(people(books["org"]))
    org = books["org"]
    books["chair"] = tracked_item(org, purchase_price=D("5"))
    with org_context(org):
        books["inventory"] = inventory_account(books["chair"])
        books["cogs"] = cogs_account(books["chair"])
        main = default_location(org)
        MovementService.record(
            [
                MovementLine(
                    books["chair"],
                    main,
                    D("100"),
                    MovementType.RECEIPT,
                    D("5"),
                    grni_account(org),
                )
            ],
            date=DAY,
            source_type="tests.opening",
            source_id="1",
            user=books["owner"],
        )
    made = draft(books, [("10", "20.00", "sales.ON.standard")])
    with org_context(org):
        line = made.lines.get()
        line.item = books["chair"]
        line.save()
    books["invoice"] = approve(made, books["owner"])
    return books


@pytest.fixture
def books() -> dict[str, Any]:
    return make_books()


def revised(books: dict[str, Any], qty: str) -> Any:
    with org_context(books["org"]):
        books["invoice"].refresh_from_db()
        opened = build_revision(books["invoice"])
    opened.lines[0]["quantity"] = D(qty)
    opened.reason = f"Quantity {qty}"
    return revise(books["invoice"], opened, books["owner"])


def on_hand(books: dict[str, Any]) -> Decimal:
    with org_context(books["org"]):
        return D(StockLevel.objects.get(item=books["chair"]).qty_on_hand)


def test_ten_to_eight_leaves_a_net_issue_of_eight(books: dict[str, Any]) -> None:
    first = books["invoice"].current_revision
    revision = revised(books, "8")
    assert on_hand(books) == 92
    assert balance(books["cogs"]) == D("40.00")
    with org_context(books["org"]):
        old = StockMovement.objects.filter(source_id=str(first.public_id)).order_by("pk")
        new = StockMovement.objects.filter(source_id=str(revision.public_id))
        assert [m.base_qty for m in old] == [D("-10"), D("10")]
        reversal = old[1]
        assert reversal.reversal_of_id == old[0].pk
        assert reversal.journal_entry.reversal_of_id == old[0].journal_entry_id
        assert old[0].journal_entry.status == "reversed"
        assert [m.base_qty for m in new] == [D("-8")]


def test_void_gives_the_stock_back(books: dict[str, Any]) -> None:
    revised(books, "12")
    assert on_hand(books) == 88
    with org_context(books["org"]):
        books["invoice"].refresh_from_db()
    void(books["invoice"], books["owner"])
    assert on_hand(books) == 100
    assert balance(books["cogs"]) == D("0.00")
    assert balance(books["inventory"]) == D("500.00")


@settings(
    max_examples=8,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(st.lists(st.integers(min_value=1, max_value=30), min_size=1, max_size=4))
def test_stock_follows_the_current_revision(quantities: list[int]) -> None:
    with transaction.atomic():  # each example in its own savepoint, rolled back
        books = make_books()
        for qty in quantities:
            revised(books, str(qty))
        current = D(quantities[-1])
        assert on_hand(books) == 100 - current
        assert balance(books["cogs"]) == current * 5
        assert balance(books["inventory"]) == (100 - current) * 5
        transaction.set_rollback(True)
