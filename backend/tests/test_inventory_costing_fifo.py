"""H-05-T07 — FifoStrategy: a receipt creates a layer, an issue consumes the oldest layers first
and returns the blended cost with its layer breakdown.

Fixture B (known answers, to the cent): layer exhaustion mid-line (an issue of 8 takes the 6 left
of the first receipt and 2 of the second), a back-order at the last receipt cost filled by the
next receipt, landed value on a layer, Σ layer values = valuation. The state round-trips through
ItemCost + CostLayer rows."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.cost_engine import FifoState
from numo9.inventory.costing import FifoStrategy, strategy
from numo9.inventory.models import CostLayer, MovementType, StockMovement
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books

pytestmark = pytest.mark.django_db

D = Decimal
R1, R2, R5, R8 = "r1", "r2", "r5", "r8"

# (operation, ref, qty / amount, receipt total) → (movement total, takes (ref, qty, value),
#  fills (ref, correction), quantity, valuation)
FIXTURE_B: list[tuple[tuple[Any, ...], tuple[Any, ...]]] = [
    (("receive", R1, "10", "500.00"), ("500.00", [], [], "10", "500.00")),
    (("receive", R2, "10", "560.00"), ("560.00", [], [], "20", "1060.00")),
    (("issue", 3, "4"), ("-200.00", [(R1, "4", "200.00")], [], "16", "860.00")),
    (
        ("issue", 4, "8"),
        ("-412.00", [(R1, "6", "300.00"), (R2, "2", "112.00")], [], "8", "448.00"),
    ),
    (("receive", R5, "3", "30.03"), ("30.03", [], [], "11", "478.03")),
    (("issue", 6, "3"), ("-168.00", [(R2, "3", "168.00")], [], "8", "310.03")),
    (
        ("issue", 7, "9"),
        ("-320.04", [(R2, "5", "280.00"), (R5, "3", "30.03")], [], "-1", "-10.01"),
    ),
    (("receive", R8, "4", "50.00"), ("50.00", [], [(7, "-2.49")], "3", "37.50")),
    (("value", R8, "6.00"), ("6.00", [], [], "3", "43.50")),
    (("issue", 10, "3"), ("-43.50", [(R8, "3", "43.50")], [], "0", "0.00")),
]


def apply(state: FifoState, op: tuple[Any, ...], refs: dict[Any, Any] | None = None) -> Any:
    kind, ref, *args = op
    ref = (refs or {}).get(ref, ref)
    if kind == "receive":
        return state.receive(ref, D(args[0]), D(args[1]), dt.date(2026, 11, 1))
    if kind == "issue":
        return state.issue(ref, D(args[0]))
    return state.value_event(ref, D(args[0]))


def test_fixture_b_known_answers_to_the_cent() -> None:
    state = FifoState()
    for op, (total, takes, fills, qty, valuation) in FIXTURE_B:
        out = apply(state, op)
        assert out.total == D(total), op
        assert [(t.ref, t.qty, t.value) for t in out.takes] == [
            (r, D(q), D(v)) for r, q, v in takes
        ], op
        assert [(f.ref, f.correction) for f in out.fills] == [(r, D(c)) for r, c in fills], op
        assert (state.qty, state.valuation) == (D(qty), D(valuation)), op
        assert state.valuation == sum((x.value for x in state.layers), D(0)) - sum(
            (b.value for b in state.backorders), D(0)
        )


def test_blended_cost_and_breakdown_of_a_line_crossing_layers() -> None:
    state = FifoState()
    state.receive("a", D("6"), D("300.00"))
    state.receive("b", D("10"), D("560.00"))
    out = state.issue("x", D("8"))
    assert out.unit(D("8")) == D("51.500000")
    assert [(t.ref, t.unit_cost) for t in out.takes] == [("a", D("50")), ("b", D("56"))]


def test_state_round_trips_through_cost_layers() -> None:
    books = stock_books()
    org, item = books["org"], books["chair"]
    chosen = strategy("fifo")
    assert isinstance(chosen, FifoStrategy)
    with org_context(org):
        refs = {
            name: StockMovement._base_manager.create(
                organisation=org,
                item=item,
                location=books["main"],
                date=dt.date(2026, 11, 1),
                type=MovementType.RECEIPT,
                base_qty=D(1),
            ).pk
            for name in (R1, R2, R5, R8)
        }
        state = FifoState()
        for op, (total, _takes, _fills, qty, valuation) in FIXTURE_B:
            out = apply(state, op, refs)
            chosen.store(org, item.pk, None, None, state)
            loaded = chosen.load(org, item.pk, None, None)
            assert loaded is not None
            state = loaded
            assert (out.total, state.qty, state.valuation) == (D(total), D(qty), D(valuation)), op
            if op[1] == 6:  # two layers open, oldest first
                layers = list(
                    CostLayer.objects.filter(item=item).values_list(
                        "receipt_movement_id", "qty_remaining", "unit_cost", "value_remaining"
                    )
                )
                assert layers == [
                    (refs[R2], D("5"), D("56.000000"), D("280.00")),
                    (refs[R5], D("3"), D("10.010000"), D("30.03")),
                ]
        assert not CostLayer.objects.filter(item=item).exists()
        assert strategy("average").load(org, item.pk, None, None) is None
