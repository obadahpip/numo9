"""H-05-T08 — the costing service replaces H-04's fixed-cost stub in MovementService.

The installed service is LedgerCostingService; issues cost at the moving average (or the FIFO
layers when chosen), transfers move value at that cost, a reversal of a corrected movement is
corrected too, a positive adjustment without a cost takes the average, and GL inventory always
equals the valuation. (The H-04 tests themselves — every tests/test_inventory_*.py — stay green:
the regression run of this task.)"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.costing import costing_service
from numo9.inventory.ledger_costing import LedgerCostingService
from numo9.inventory.models import CostLayer, ItemCost, MovementType, StockMovement
from numo9.inventory.movements import MovementService
from numo9.tenancy.context import org_context
from tests.costing_helpers import D, corrections, effective, move, tied, transfer, use_method
from tests.inventory_books import stock_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    return stock_books()


def test_the_stub_is_replaced() -> None:
    assert isinstance(costing_service(), LedgerCostingService)


def test_issue_at_the_moving_average(books: dict[str, Any]) -> None:
    move(books, "10", "5.00")
    move(books, "10", "6.00")
    issue = move(books, "-4")
    assert (issue.unit_cost, issue.total_cost, issue.cost_basis) == (
        D("5.500000"),
        D("-22.00"),
        "costing",
    )
    with org_context(books["org"]):
        state = ItemCost.objects.get(item=books["chair"], location__isnull=True)
    assert (state.quantity, state.value, state.avg_cost) == (D("16"), D("88.00"), D("5.500000"))
    assert tied(books)


def test_transfer_moves_value_at_the_average(books: dict[str, Any]) -> None:
    move(books, "10", "5.00")
    move(books, "10", "6.00")
    out, back_in = transfer(books, "3")
    assert (out.total_cost, back_in.total_cost) == (D("-16.50"), D("16.50"))
    assert (out.cost_basis, back_in.cost_basis) == ("costing", "transfer")
    with org_context(books["org"]):
        assert ItemCost.objects.get(item=books["chair"]).quantity == D("20")  # pooled
    assert tied(books)


def test_location_costing_carries_the_source_cost(books: dict[str, Any]) -> None:
    use_method(books, "average", per_location=True)
    move(books, "10", "5.00")
    move(books, "10", "9.00", where="store")
    out, back_in = transfer(books, "2")
    assert (out.total_cost, back_in.total_cost) == (D("-10.00"), D("10.00"))
    with org_context(books["org"]):
        store = ItemCost.objects.get(item=books["chair"], location=books["store"])
    assert (store.quantity, store.value, store.avg_cost) == (D("12"), D("100.00"), D("8.333333"))
    assert tied(books)


def test_fifo_when_chosen(books: dict[str, Any]) -> None:
    use_method(books, "fifo")
    move(books, "6", "5.00")
    move(books, "10", "6.00")
    issue = move(books, "-8")
    assert (issue.total_cost, issue.unit_cost) == (D("-42.00"), D("5.250000"))
    with org_context(books["org"]):
        assert list(CostLayer.objects.values_list("qty_remaining", "value_remaining")) == [
            (D("8"), D("48.00"))
        ]
    assert tied(books)


def test_positive_adjustment_without_cost_takes_the_average(books: dict[str, Any]) -> None:
    move(books, "10", "5.00")
    move(books, "10", "6.00")
    found = move(books, "2", kind=MovementType.ADJUSTMENT, contra=books["cogs"])
    assert (found.unit_cost, found.total_cost, found.cost_basis) == (
        D("5.500000"),
        D("11.00"),
        "costing",
    )


def test_reversal_of_a_corrected_issue_is_corrected(books: dict[str, Any]) -> None:
    books["chair"].allow_backorder = True
    books["chair"].save()
    move(books, "10", "5.00")
    issue = move(books, "-12")  # 10 @ 5 + 2 back-ordered @ 5
    move(books, "10", "8.00")  # fills the 2 at 8: issue costs 6 more
    assert corrections(books, issue) == [D("-6.00")]
    assert effective(issue) == D("-66.00")
    with org_context(books["org"]):
        done = MovementService.reverse([issue], date=issue.date, reason="Entered twice")
    [reversal] = done.movements
    assert reversal.total_cost == D("60.00") and corrections(books, reversal) == [D("6.00")]
    assert effective(reversal) == -effective(issue)
    with org_context(books["org"]):
        state = ItemCost.objects.get(item=books["chair"])
    assert (state.quantity, state.value) == (D("20"), D("130.00"))
    assert tied(books)


def test_missing_cache_is_rebuilt_from_the_movements(books: dict[str, Any]) -> None:
    move(books, "10", "5.00")
    move(books, "10", "6.00")
    with org_context(books["org"]):
        ItemCost.objects.all().delete()
    issue = move(books, "-4")
    assert issue.total_cost == D("-22.00")
    with org_context(books["org"]):
        assert StockMovement.objects.filter(type="revaluation").count() == 0
    with org_context(books["org"]):
        assert Decimal(ItemCost.objects.get(item=books["chair"]).value) == D("88.00")
