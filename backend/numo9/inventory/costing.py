"""The cost of a stock movement — the interface H-05 implements (``CostingService``), and the
**temporary fixed-cost stub** H-04 uses until then (``FixedCostStub``).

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

from .models import COST_PLACES, StockMovement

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
    """What H-05 implements (moving average / FIFO)."""

    def receipt_cost(self, item: Any, location: Any, qty: Decimal, date: dt.date) -> Decimal: ...

    def issue_cost(self, item: Any, location: Any, qty: Decimal, date: dt.date) -> Decimal: ...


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
