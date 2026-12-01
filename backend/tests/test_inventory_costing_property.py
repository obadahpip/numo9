"""H-05-T17 — property test: inventory value = Σ layers (FIFO) / quantity × average (moving
average) after random sequences.

1. **The cost machine** (pure, many examples): random receipts, issues (back-orders included) and
   value events on AverageState / FifoState; the value always equals the ledger the outcomes
   would post (Σ totals + Σ corrections), FIFO value = Σ layer values − Σ back-orders, and with
   stock on hand quantity × average equals the value within the average's rounding (6 decimals).
2. **Through the real services**: random receipts (some back-dated), issues, transfers either way
   and reversals through MovementService, moving average and FIFO, organisation-wide or per
   location; after each sequence, for every costing scope the cached value equals the Σ total
   cost of its movements (the valuation), the quantity equals Σ base quantities, FIFO value equals
   Σ CostLayer values, quantity × average ≈ value, and GL inventory = valuation (tie-out).

Routine runs: NUMO9_COSTING_PROPERTY_EXAMPLES (default 25 sequences per configuration) and 400
machine examples per method.
"""

from __future__ import annotations

import datetime as dt
import os
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction
from django.db.models import Sum
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.inventory.cost_engine import AverageState, FifoState, money
from numo9.inventory.models import CostLayer, InventoryError, ItemCost, StockMovement
from numo9.inventory.movements import MovementService
from numo9.tenancy.context import org_context
from tests.costing_helpers import D, move, tied, transfer, use_method
from tests.inventory_books import stock_books
from tests.inventory_helpers import tracked_item

pytestmark = pytest.mark.django_db
SEQUENCES = int(os.environ.get("NUMO9_COSTING_PROPERTY_EXAMPLES", "25"))
COSTS = st.sampled_from(["5", "7.5", "12.345678", "0.01", "3.333333", "1000"])
QTY = st.integers(min_value=1, max_value=12)

MACHINE_OPS = st.lists(
    st.one_of(
        st.tuples(st.just("receive"), QTY, COSTS),
        st.tuples(st.just("issue"), QTY),
        st.tuples(st.just("value"), st.integers(min_value=-500, max_value=5000)),
    ),
    min_size=1,
    max_size=25,
)


def _machine(state: Any, ops: list[tuple[Any, ...]]) -> None:
    ledger = Decimal(0)
    for n, op in enumerate(ops):
        if op[0] == "receive":
            total = money(D(op[1]) * D(op[2]))
            out = state.receive(n, D(op[1]), total)
        elif op[0] == "issue":
            out = state.issue(n, D(op[1]))
        else:
            if state.qty <= 0:
                continue  # landed cost only on stock on hand
            out = state.value_event(n, D(op[1]) / 100)
        ledger += out.total + sum((f.correction for f in out.fills), Decimal(0))
        assert state.valuation == ledger
        if isinstance(state, FifoState):
            layers = sum((x.value for x in state.layers), Decimal(0))
            orders = sum((b.value for b in state.backorders), Decimal(0))
            assert layers - orders == ledger
            assert all(x.qty >= 0 for x in state.layers)
        elif state.qty > 0 and state.value >= 0:
            assert abs(state.qty * state.average - state.value) <= state.qty * D("0.0000005")


@settings(max_examples=400, deadline=None)
@given(ops=MACHINE_OPS)
def test_average_machine_value_is_qty_times_average(ops: list[tuple[Any, ...]]) -> None:
    _machine(AverageState(), ops)


@settings(max_examples=400, deadline=None)
@given(ops=MACHINE_OPS)
def test_fifo_machine_value_is_the_sum_of_layers(ops: list[tuple[Any, ...]]) -> None:
    _machine(FifoState(), ops)


# ---- through the services ---------------------------------------------------------------------

DAY = dt.date(2026, 11, 20)
SERVICE_OPS = st.lists(
    st.one_of(
        st.tuples(
            st.just("receive"),
            st.sampled_from(["chair", "table"]),
            st.sampled_from(["main", "store"]),
            QTY,
            COSTS,
            st.integers(min_value=-4, max_value=2),
        ),
        st.tuples(
            st.just("issue"),
            st.sampled_from(["chair", "table"]),
            st.sampled_from(["main", "store"]),
            QTY,
            st.integers(min_value=-2, max_value=2),
        ),
        st.tuples(st.just("transfer"), st.booleans(), QTY),
        st.tuples(st.just("reverse"), st.integers(min_value=0, max_value=5)),
    ),
    min_size=1,
    max_size=10,
)
CONFIGS = [("average", False), ("fifo", False), ("average", True), ("fifo", True)]


@pytest.fixture(params=CONFIGS, ids=["average", "fifo", "average-location", "fifo-location"])
def world(request: pytest.FixtureRequest) -> dict[str, Any]:
    books = stock_books()
    books["table"] = tracked_item(books["org"], "TB-200", name="Maple table")
    method, per_location = request.param
    if (method, per_location) != ("average", False):
        use_method(books, method, per_location)
    books["method"] = method
    return books


def _apply(books: dict[str, Any], made: list[Any], op: tuple[Any, ...]) -> None:
    try:
        with transaction.atomic():
            if op[0] == "receive":
                _, item, where, qty, cost, shift = op
                day = DAY + dt.timedelta(days=shift)
                made.append(move(books, str(qty), cost, item=books[item], where=where, day=day))
            elif op[0] == "issue":
                _, item, where, qty, shift = op
                day = DAY + dt.timedelta(days=shift)
                made.append(move(books, f"-{qty}", item=books[item], where=where, day=day))
            elif op[0] == "transfer":
                src, dst = ("main", "store") if op[1] else ("store", "main")
                transfer(books, str(op[2]), src, dst, day=DAY + dt.timedelta(days=3))
            elif made:
                target = made[op[1] % len(made)]
                with org_context(books["org"]):
                    MovementService.reverse(
                        [target], date=DAY + dt.timedelta(days=3), reason="Property"
                    )
    except InventoryError:
        pass  # refused (insufficient stock, reversed twice…): nothing changed


def _check(books: dict[str, Any]) -> None:
    assert tied(books)
    with org_context(books["org"]):
        for state in ItemCost.objects.all():
            rows = StockMovement.objects.filter(item_id=state.item_id)
            layers = CostLayer.objects.filter(item_id=state.item_id)
            if state.location_id is not None:
                rows = rows.filter(location_id=state.location_id)
                layers = layers.filter(location_id=state.location_id)
            totals = rows.aggregate(q=Sum("base_qty"), v=Sum("total_cost"))
            key = (state.item_id, state.location_id)
            assert state.value == (totals["v"] or 0), key  # cached value = valuation
            assert state.quantity == (totals["q"] or 0), key
            if books["method"] == "fifo":
                in_layers = layers.aggregate(v=Sum("value_remaining"))["v"] or 0
                orders = sum((D(b["value"]) for b in state.backorders), D(0))
                assert in_layers - orders == state.value, key  # value = Σ layers
            elif state.quantity > 0:
                drift = abs(D(state.quantity) * D(state.avg_cost) - D(state.value))
                assert drift <= D(state.quantity) * D("0.0000005"), key  # value = qty × average


@settings(
    max_examples=SEQUENCES,
    deadline=None,
    suppress_health_check=[
        HealthCheck.function_scoped_fixture,
        HealthCheck.too_slow,
        HealthCheck.data_too_large,
    ],
)
@given(ops=SERVICE_OPS)
def test_value_equals_layers_or_qty_times_average(
    world: dict[str, Any], ops: list[tuple[Any, ...]]
) -> None:
    with transaction.atomic():  # each example in its own savepoint, rolled back
        made: list[Any] = []
        for op in ops:
            _apply(world, made, op)
        _check(world)
        transaction.set_rollback(True)
