"""H-05-T06 — MovingAverageStrategy: a receipt updates the average, an issue is costed at it.

Fixture A (known answers, to the cent): the plan's formula new_avg = (old_qty × old_avg +
rcpt_qty × rcpt_cost) ÷ (old_qty + rcpt_qty); issues at the current average; the whole quantity
takes the whole value; an issue beyond on hand at the last known cost, corrected by the next
receipt; value without quantity (landed cost). Each step runs through the strategy's state kept in
ItemCost (stored and read back), so the cached state is exact."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.cost_engine import AverageState
from numo9.inventory.costing import MovingAverageStrategy, strategy
from numo9.inventory.models import ItemCost
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books

pytestmark = pytest.mark.django_db

D = Decimal

# (operation, ref, qty / amount, receipt total) → (movement total, fills (ref, correction),
#  quantity, value, average) after the step.
FIXTURE_A: list[tuple[tuple[Any, ...], tuple[Any, ...]]] = [
    (("receive", 1, "10", "500.00"), ("500.00", [], "10", "500.00", "50.000000")),
    (("receive", 2, "10", "560.00"), ("560.00", [], "20", "1060.00", "53.000000")),
    (("issue", 3, "4"), ("-212.00", [], "16", "848.00", "53.000000")),
    (("receive", 4, "5", "300.50"), ("300.50", [], "21", "1148.50", "54.690476")),
    (("issue", 5, "3"), ("-164.07", [], "18", "984.43", "54.690556")),
    (("issue", 6, "18"), ("-984.43", [], "0", "0.00", "54.690556")),
    (("issue", 7, "2"), ("-109.38", [], "-2", "-109.38", "54.690556")),
    (("receive", 8, "10", "580.00"), ("580.00", [(7, "-6.62")], "8", "464.00", "58.000000")),
    (("value", 9, "16.00"), ("16.00", [], "8", "480.00", "60.000000")),
    (("issue", 10, "8"), ("-480.00", [], "0", "0.00", "60.000000")),
]


def apply(state: AverageState, op: tuple[Any, ...]) -> Any:
    kind, ref, *args = op
    if kind == "receive":
        return state.receive(ref, D(args[0]), D(args[1]))
    if kind == "issue":
        return state.issue(ref, D(args[0]))
    return state.value_event(ref, D(args[0]))


def test_fixture_a_known_answers_to_the_cent() -> None:
    state = AverageState()
    for op, (total, fills, qty, value, average) in FIXTURE_A:
        out = apply(state, op)
        assert out.total == D(total), op
        assert [(f.ref, f.correction) for f in out.fills] == [(r, D(c)) for r, c in fills], op
        assert (state.qty, state.value, state.average) == (D(qty), D(value), D(average)), op


def test_plan_formula_on_each_receipt() -> None:
    state = AverageState()
    state.receive(1, D("7"), D("21.35"))
    old_qty, old_avg = state.qty, state.average
    state.receive(2, D("13"), D("52.13"))
    expected = (old_qty * old_avg + D("13") * (D("52.13") / D("13"))) / (old_qty + D("13"))
    assert state.average == expected.quantize(D("0.000001"))


def test_state_round_trips_through_item_cost() -> None:
    books = stock_books()
    org, item = books["org"], books["chair"]
    chosen = strategy("average")
    assert isinstance(chosen, MovingAverageStrategy)
    with org_context(org):
        assert chosen.load(org, item.pk, None, None) is None
        state = AverageState()
        for op, (total, _fills, qty, value, average) in FIXTURE_A:
            out = apply(state, op)
            chosen.store(org, item.pk, None, None, state)
            loaded = chosen.load(org, item.pk, None, None)
            assert loaded is not None
            state = loaded
            assert (out.total, state.qty, state.value, state.average) == (
                D(total),
                D(qty),
                D(value),
                D(average),
            ), op
        row = ItemCost.objects.get(item=item, location__isnull=True)
        assert (row.method, row.avg_cost, row.backorders) == ("average", D("60.000000"), [])
        # Built under another setting (a FIFO start, a later regime): stale → None.
        assert strategy("fifo").load(org, item.pk, None, None) is None
        assert chosen.load(org, item.pk, None, "2027-01-01") is None


def test_back_order_kept_in_the_cached_state() -> None:
    books = stock_books()
    org, item = books["org"], books["chair"]
    chosen = strategy("average")
    with org_context(org):
        state = AverageState(last_cost=D("5"))
        state.issue(41, D("3"))
        chosen.store(org, item.pk, books["main"].pk, None, state)
        row = ItemCost.objects.get(item=item, location=books["main"])
        assert row.backorders == [{"movement": 41, "qty": "3", "value": "15.00"}]
        loaded = chosen.load(org, item.pk, books["main"].pk, None)
        assert loaded is not None
        fills = loaded.receive(42, D("5"), D("30")).fills
        assert [(f.ref, f.qty, f.correction) for f in fills] == [(41, D("3"), D("-3.00"))]
