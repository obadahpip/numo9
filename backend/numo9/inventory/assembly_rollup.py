"""Cost roll-up and max-buildable of a bill of materials (H-08-T04).

``roll_up(bom, location, quantity=1, date=None)`` — what building ``quantity`` assembled units
at ``location`` would cost **now**: per component the **needed quantity** (``needed``), its
**current unit cost** (the costing method's issue quote at the location on the date — moving
average, or the oldest FIFO layer — ``costing_service().issue_cost``) and the line cost (needed ×
unit cost, to the cent); then the components' total, the labour / overhead (the version's
``labour_cost`` per unit × quantity, to the cent), the total and the cost per unit. A preview:
the build posts at the costs on its own date (H-08-T05).

``needed(line, quantity)`` — quantity × qty per unit × (1 + scrap %), **rounded up** to the
component's quantity precision (whole units for a serial-tracked component): a build never
consumes less than the bill says, and the rounding is the same in the preview, the availability
check and the build.

``max_buildable(bom, location)`` — how many **whole** assembled units the stock on hand at the
location allows: per component, on hand ÷ gross quantity per unit (rounded down, then lowered
until the rounded-up need fits); the lowest wins and its component is the **limiting
component**. A component that may be back-ordered (``Item.backorder_allowed``) is reported but
never limits (it doesn't block a build either); when every component may be back-ordered there is
no limit (``quantity`` None).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import Any

from django.utils import timezone

from numo9.items.models import TrackingMode

from .assembly_models import BillOfMaterials, BomLine
from .costing import costing_service, unit_cost
from .models import StockLevel

ZERO = Decimal(0)
CENT = Decimal("0.01")
COST_QUANTUM = Decimal("0.000001")


def precision_of(item: Any) -> int:
    """Decimals a quantity of ``item`` is kept to: none for serial numbers (one unit each)."""
    if item.tracking_mode == TrackingMode.SERIAL:
        return 0
    return int(item.quantity_precision)


def needed(qty_per_unit: Any, scrap_pct: Any, quantity: Any, component: Any) -> Decimal:
    """Quantity of ``component`` consumed by ``quantity`` assembled units (module docstring)."""
    raw = Decimal(quantity) * Decimal(qty_per_unit) * (1 + Decimal(scrap_pct or 0) / 100)
    step = Decimal(1).scaleb(-precision_of(component))
    return raw.quantize(step, rounding=ROUND_CEILING)


def current_cost(item: Any, location: Any, date: dt.date) -> Decimal:
    """The unit cost an issue of ``item`` at ``location`` would take on ``date``."""
    return unit_cost(costing_service().issue_cost(item, location, Decimal(1), date))


def _lines(bom: BillOfMaterials) -> list[BomLine]:
    return list(
        BomLine._base_manager.filter(bom=bom, deleted_at__isnull=True)
        .select_related("component__base_unit")
        .order_by("position", "pk")
    )


@dataclass(frozen=True)
class RollUpLine:
    line: BomLine
    needed: Decimal
    unit_cost: Decimal
    cost: Decimal


@dataclass(frozen=True)
class RollUp:
    quantity: Decimal
    lines: list[RollUpLine]
    components: Decimal
    labour: Decimal

    @property
    def total(self) -> Decimal:
        return self.components + self.labour

    @property
    def unit_cost(self) -> Decimal:
        if not self.quantity:
            return ZERO
        return (self.total / self.quantity).quantize(COST_QUANTUM, rounding=ROUND_HALF_UP)


def roll_up(
    bom: BillOfMaterials, location: Any, quantity: Any = 1, date: dt.date | None = None
) -> RollUp:
    """The cost of building ``quantity`` units at ``location`` (module docstring)."""
    day = date or timezone.localdate()
    qty = Decimal(quantity)
    rows: list[RollUpLine] = []
    for line in _lines(bom):
        need = needed(line.qty, line.scrap_pct, qty, line.component)
        cost = current_cost(line.component, location, day)
        rows.append(
            RollUpLine(line, need, cost, (need * cost).quantize(CENT, rounding=ROUND_HALF_UP))
        )
    components = sum((row.cost for row in rows), ZERO)
    labour = (Decimal(bom.labour_cost or 0) * qty).quantize(CENT, rounding=ROUND_HALF_UP)
    return RollUp(qty, rows, components, labour)


@dataclass(frozen=True)
class Availability:
    line: BomLine
    on_hand: Decimal
    gross_per_unit: Decimal
    #: Whole units this component allows (None: back-ordering allowed, never limits).
    can_build: Decimal | None
    backorder_allowed: bool


@dataclass(frozen=True)
class MaxBuildable:
    #: Whole assembled units the stock allows (None: no limit — every component back-orders).
    quantity: Decimal | None
    limiting: BomLine | None
    components: list[Availability] = field(default_factory=list)


def on_hand_at(items: list[Any], location: Any) -> dict[int, Decimal]:
    return {
        int(item_id): Decimal(qty)
        for item_id, qty in StockLevel._base_manager.filter(
            organisation_id=location.organisation_id,
            location_id=location.pk,
            item_id__in=[item.pk for item in items],
        ).values_list("item_id", "qty_on_hand")
    }


def _units_allowed(line: BomLine, on_hand: Decimal) -> Decimal:
    gross = line.gross_qty
    if on_hand <= 0 or gross <= 0:
        return ZERO
    units = (on_hand / gross).quantize(Decimal(1), rounding=ROUND_FLOOR)
    while units > 0 and needed(line.qty, line.scrap_pct, units, line.component) > on_hand:
        units -= 1
    return units


def max_buildable(bom: BillOfMaterials, location: Any) -> MaxBuildable:
    """Whole units buildable from the stock at ``location`` (module docstring)."""
    lines = _lines(bom)
    held = on_hand_at([line.component for line in lines], location)
    rows: list[Availability] = []
    best: Decimal | None = None
    limiting: BomLine | None = None
    for line in lines:
        on_hand = held.get(line.component_id, ZERO)
        backorder = bool(line.component.backorder_allowed)
        allowed = None if backorder else _units_allowed(line, on_hand)
        rows.append(Availability(line, on_hand, line.gross_qty, allowed, backorder))
        if allowed is not None and (best is None or allowed < best):
            best, limiting = allowed, line
    return MaxBuildable(best, limiting, rows)
