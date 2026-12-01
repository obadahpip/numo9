"""The cost of a stock movement — the interface H-05 implements (``CostingService``), its
strategies (``MovingAverageStrategy``, ``FifoStrategy``: the cost machine of
``numo9.inventory.cost_engine`` with its state kept in ``ItemCost`` / ``CostLayer``), and the
**fixed-cost stub** H-04 used until H-05 (``FixedCostStub``, kept for tests that replace the
costing).

``MovementService`` (H-04-T05) asks ``costing_service()`` for the unit cost (per base unit) of
each movement that has none of its own:

- ``receipt_cost(item, location, qty, date)`` — a receipt with no cost on its source document
  (an opening adjustment without a typed cost, a transfer in…);
- ``issue_cost(item, location, qty, date)`` — an issue, a negative adjustment, a transfer out.

``FixedCostStub`` answers both with one fixed cost per item: the item's **base cost**
(``Item.purchase_price``, its standard cost), else the unit cost of its **last receipt**, else 0.
It keeps no cost state: H-05-T08 replaces it with the moving-average / FIFO ``CostingService``
through ``set_costing_service`` (or ``using_costing_service`` in tests), without touching
``MovementService``. Receipts that carry a cost from their document (a goods receipt at the PO
price, a bill line, a typed adjustment cost) are recorded at that cost and never ask.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol

from .cost_engine import AverageState, Backorder, CostState, FifoState, Layer, ref_id
from .models import COST_PLACES, CostingMethod, CostLayer, ItemCost, StockMovement

ZERO = Decimal(0)
COST_QUANTUM = Decimal(1).scaleb(-COST_PLACES)
CENT = Decimal("0.01")


def unit_cost(value: Any) -> Decimal:
    """A unit cost to 6 decimals (half up), never negative."""
    cost = Decimal(value or 0).quantize(COST_QUANTUM, rounding=ROUND_HALF_UP)
    return max(cost, ZERO)


def total_cost(qty: Decimal, cost: Decimal) -> Decimal:
    """qty × unit cost to the cent (half up), with the quantity's sign."""
    return (Decimal(qty) * Decimal(cost)).quantize(CENT, rounding=ROUND_HALF_UP)


class CostingService(Protocol):
    """What H-05 implements (moving average / FIFO): the **quote** of a unit cost without
    changing anything — ``receipt_cost`` for stock coming in without a cost of its own,
    ``issue_cost`` for stock going out. The full service (``numo9.inventory.ledger_costing``,
    H-05-T08) also costs and records each movement through a strategy below."""

    def receipt_cost(self, item: Any, location: Any, qty: Decimal, date: dt.date) -> Decimal: ...

    def issue_cost(self, item: Any, location: Any, qty: Decimal, date: dt.date) -> Decimal: ...


# ---- strategies (H-05-T06, T07) ----------------------------------------------------------------


def _backorders(rows: Any) -> list[Backorder]:
    return [
        Backorder(row.get("movement"), Decimal(row["qty"]), Decimal(row["value"]))
        for row in rows or []
    ]


def _backorder_rows(state: CostState) -> list[dict[str, Any]]:
    return [
        {"movement": ref_id(order.ref), "qty": str(order.qty), "value": str(order.value)}
        for order in state.backorders
    ]


class CostingStrategy(Protocol):
    """A costing method: a fresh state, and its state for a scope kept in the database (read
    under a row lock, ``None`` when missing or built under another setting)."""

    method: str

    def new(self) -> CostState: ...

    def load(self, organisation: Any, item_id: int, location_id: int | None, start: Any) -> Any: ...

    def store(
        self,
        organisation: Any,
        item_id: int,
        location_id: int | None,
        start: Any,
        state: CostState,
    ) -> None: ...


def scope_filter(organisation: Any, item_id: int, location_id: int | None) -> dict[str, Any]:
    """The rows of one costing scope (``location_id`` None: organisation-wide)."""
    where: dict[str, Any] = {"organisation_id": organisation.pk, "item_id": item_id}
    if location_id is None:
        where["location__isnull"] = True
    else:
        where["location_id"] = location_id
    return where


def _cost_row(organisation: Any, item_id: int, location_id: int | None) -> ItemCost | None:
    return (
        ItemCost._base_manager.select_for_update()
        .filter(**scope_filter(organisation, item_id, location_id))
        .first()
    )


def _store_row(
    organisation: Any,
    item_id: int,
    location_id: int | None,
    start: Any,
    state: CostState,
    method: str,
) -> None:
    row = _cost_row(organisation, item_id, location_id) or ItemCost(
        organisation_id=organisation.pk, item_id=item_id, location_id=location_id
    )
    row.method = method
    row.regime_start = start
    row.quantity = state.qty
    row.value = state.valuation
    row.avg_cost = max(state.average, ZERO)
    row.last_cost = max(state.last_cost, ZERO)
    row.backorders = _backorder_rows(state)
    row.save()


class MovingAverageStrategy:
    """Moving weighted average (H-05-T06): a receipt updates the average, an issue is costed at
    it (``AverageState``); the state is one ``ItemCost`` row per scope."""

    method: str = CostingMethod.AVERAGE.value

    def new(self) -> CostState:
        return AverageState()

    def load(
        self, organisation: Any, item_id: int, location_id: int | None, start: Any
    ) -> AverageState | None:
        row = _cost_row(organisation, item_id, location_id)
        if row is None or row.method != self.method or row.regime_start != start:
            return None
        return AverageState(
            Decimal(row.quantity),
            Decimal(row.value),
            Decimal(row.last_cost),
            _backorders(row.backorders),
        )

    def store(
        self,
        organisation: Any,
        item_id: int,
        location_id: int | None,
        start: Any,
        state: CostState,
    ) -> None:
        _store_row(organisation, item_id, location_id, start, state, self.method)


class FifoStrategy:
    """FIFO (H-05-T07): a receipt creates a layer, an issue consumes the oldest layers first and
    is costed at the values taken (blended cost, breakdown per layer) — ``FifoState``; the state
    is the scope's ``ItemCost`` row (totals, last cost, back-orders) and its ``CostLayer`` rows."""

    method: str = CostingMethod.FIFO.value

    def new(self) -> CostState:
        return FifoState()

    def load(
        self, organisation: Any, item_id: int, location_id: int | None, start: Any
    ) -> FifoState | None:
        row = _cost_row(organisation, item_id, location_id)
        if row is None or row.method != self.method or row.regime_start != start:
            return None
        layers = [
            Layer(
                layer.receipt_movement_id,
                layer.date,
                Decimal(layer.qty_in),
                Decimal(layer.qty_remaining),
                Decimal(layer.value_remaining),
            )
            for layer in CostLayer._base_manager.filter(
                **scope_filter(organisation, item_id, location_id)
            ).order_by("sequence", "pk")
        ]
        return FifoState(layers, Decimal(row.last_cost), _backorders(row.backorders))

    def store(
        self,
        organisation: Any,
        item_id: int,
        location_id: int | None,
        start: Any,
        state: CostState,
    ) -> None:
        assert isinstance(state, FifoState)  # noqa: S101 — FIFO strategy keeps FIFO state
        _store_row(organisation, item_id, location_id, start, state, self.method)
        CostLayer._base_manager.filter(**scope_filter(organisation, item_id, location_id)).delete()
        CostLayer._base_manager.bulk_create(
            CostLayer(
                organisation_id=organisation.pk,
                item_id=item_id,
                location_id=location_id,
                receipt_movement_id=ref_id(layer.ref),
                date=layer.date or start or dt.date(1900, 1, 1),
                sequence=index,
                qty_in=max(layer.qty_in, layer.qty),
                qty_remaining=layer.qty,
                unit_cost=layer.unit_cost,
                value_remaining=layer.value,
            )
            for index, layer in enumerate(state.layers)
        )


STRATEGIES: dict[str, CostingStrategy] = {
    CostingMethod.AVERAGE.value: MovingAverageStrategy(),
    CostingMethod.FIFO.value: FifoStrategy(),
}


def strategy(method: str) -> CostingStrategy:
    return STRATEGIES[method]


class FixedCostStub:
    """H-04's temporary costing (module docstring): one fixed cost per item."""

    def fixed_cost(self, item: Any) -> Decimal:
        if item.purchase_price is not None:
            return unit_cost(item.purchase_price)
        last = (
            StockMovement._base_manager.filter(
                organisation_id=item.organisation_id, item_id=item.pk, base_qty__gt=0
            )
            .exclude(unit_cost=0)
            .order_by("-date", "-pk")
            .values_list("unit_cost", flat=True)
            .first()
        )
        return unit_cost(last) if last is not None else ZERO

    def receipt_cost(self, item: Any, location: Any, qty: Decimal, date: dt.date) -> Decimal:
        return self.fixed_cost(item)

    def issue_cost(self, item: Any, location: Any, qty: Decimal, date: dt.date) -> Decimal:
        return self.fixed_cost(item)


_service: CostingService = FixedCostStub()


def costing_service() -> CostingService:
    return _service


def set_costing_service(service: CostingService) -> CostingService:
    """Install the costing (H-05-T08); returns the previous one."""
    global _service
    previous, _service = _service, service
    return previous


@contextmanager
def using_costing_service(service: CostingService) -> Iterator[CostingService]:
    previous = set_costing_service(service)
    try:
        yield service
    finally:
        set_costing_service(previous)
