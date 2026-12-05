"""Reorder suggestions (H-07-T04): what to order, how much, from whom.

``suggest(organisation, location=None, include_all=False)`` → one ``Suggestion`` per live reorder
rule with a reorder point above zero whose compared quantity (on hand, or available) is **below
the reorder point** (every such rule with ``include_all``), for active tracked items:

- **on order** — what approved purchase orders still expect (approved / partially received POs:
  ordered − received, in the base unit). Goods receipts land at the default location (H-04-T06),
  so on order counts there; other locations have none;
- **base quantity** = max(reorder qty — or the **EOQ** when the rule says "use EOQ" —,
  max level − (on hand + on order)) when the rule has a max level, else the reorder qty / EOQ;
- **covered** — the inventory position (compared quantity + on order) is already at or above the
  reorder point: the open POs cover it, the suggestion is 0;
- **rounding** — up to whole units for a count unit (each, box…), else up to the item's quantity
  precision (at most 4 decimals, the PO line's); then up to a **multiple of the preferred
  supplier's minimum order quantity** (``ItemSupplier.min_order_qty``, read in the item's base unit)
  — so never below it;
- **supplier** — the item's preferred supplier (H-01-T05) and its last cost; without one the
  suggestion has no supplier ("Choose supplier") and the screen asks for one;
- **unit cost** — the supplier's last cost (when in the PO currency, CAD), else the item's
  purchase price.

**EOQ** (H-11): ``set_eoq_provider(provider, scope=None)`` installs the EOQ engine — a callable
``(rule) -> Decimal | EoqResult | None`` (``numo9.inventory.eoq.eoq_for_rule``, installed by
``InventoryConfig.ready``) and optionally a ``scope(organisation)`` context manager that lets one
engine serve a whole list. ``eoq_status``: "off" (the rule doesn't ask), "used" (the EOQ replaces
the reorder quantity; ``formula_versions`` and ``eoq_detail`` — the engine's result with its
explanation — are kept on the suggestion), "withheld" (the engine explained why there is no EOQ —
no demand, no holding cost, a formula error…: ``eoq_message``; the reorder quantity is used, so a
rule with reorder qty 0 suggests nothing), "unavailable" (no engine installed: the reorder
quantity). Documented in ``docs/specs/inventory-reorder.md``.

``grouped(suggestions)`` → ``SupplierGroup`` per preferred supplier (by name; no supplier last),
with the estimated total of each.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, Decimal
from typing import Any

from django.db.models import F

from numo9.tenancy.context import org_context

from .models import ReorderRule, StockLevel
from .reorder import compared_qty

ZERO = Decimal(0)
CENT = Decimal("0.01")
#: Decimals of a purchase-order line quantity.
PO_PLACES = 4
#: The PO currency of the drafts (POs are in the base currency, E-01).
PO_CURRENCY = "CAD"

EoqProvider = Callable[[ReorderRule], Any]
EoqScope = Callable[[Any], AbstractContextManager[Any]]


def _no_eoq(rule: ReorderRule) -> Decimal | None:
    """No EOQ engine installed: no EOQ (the reorder quantity is used)."""
    return None


def _no_scope(organisation: Any) -> AbstractContextManager[Any]:
    return nullcontext()


_eoq_provider: EoqProvider = _no_eoq
_eoq_scope: EoqScope = _no_scope


def eoq_scope(organisation: Any) -> AbstractContextManager[Any]:
    """The installed EOQ engine's scope: one engine for every rule computed inside it."""
    return _eoq_scope(organisation)


def set_eoq_provider(provider: EoqProvider | None, scope: EoqScope | None = None) -> EoqProvider:
    """Install the EOQ engine (H-11); ``None`` restores the fallback. Returns the previous one."""
    global _eoq_provider, _eoq_scope
    previous, _eoq_provider = _eoq_provider, provider or _no_eoq
    _eoq_scope = scope or _no_scope
    return previous


@dataclass
class Suggestion:
    rule: ReorderRule
    item: Any
    location: Any
    on_hand: Decimal
    reserved: Decimal
    compared: Decimal
    on_order: Decimal
    reorder_point: Decimal
    reorder_qty: Decimal
    max_level: Decimal | None
    eoq: Decimal | None
    eoq_status: str
    base_qty: Decimal
    moq: Decimal | None
    qty: Decimal
    below: bool
    covered: bool
    supplier: Any = None
    supplier_link: Any = None
    unit_cost: Decimal | None = None
    #: H-11: the EOQ engine's result (explanation, safety stock, reorder point) and the formula
    #: versions it used — stored with the suggestion.
    eoq_detail: Any = None
    formula_versions: dict[str, Any] = field(default_factory=dict)
    eoq_message: str = ""

    @property
    def amount(self) -> Decimal:
        return (self.qty * (self.unit_cost or ZERO)).quantize(CENT)


@dataclass
class SupplierGroup:
    supplier: Any
    suggestions: list[Suggestion] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return sum((s.amount for s in self.suggestions), ZERO)


def on_order_by_item(organisation: Any, item_ids: Sequence[int]) -> dict[int, Decimal]:
    """Ordered − received on approved and partially received POs, per item, in base units."""
    from numo9.purchases.models import PurchaseOrderLine, PurchaseOrderStatus

    rows = (
        PurchaseOrderLine._base_manager.filter(
            organisation_id=organisation.pk,
            item_id__in=list(item_ids),
            document__deleted_at__isnull=True,
            document__status__in=(
                PurchaseOrderStatus.APPROVED,
                PurchaseOrderStatus.PARTIALLY_RECEIVED,
            ),
            quantity__gt=F("quantity_received"),
        )
        .select_related("item")
        .only("item_id", "quantity", "quantity_received", "base_qty")
    )
    found: dict[int, Decimal] = {}
    for line in rows:
        ordered = Decimal(line.quantity)
        outstanding = ordered - Decimal(line.quantity_received)
        # Base quantity per entered unit (2 box of 12 → 24): base_qty / quantity.
        ratio = Decimal(line.base_qty) / ordered if line.base_qty is not None and ordered else 1
        key = int(line.item_id or 0)
        found[key] = found.get(key, ZERO) + outstanding * ratio
    return found


def round_up(qty: Decimal, item: Any, moq: Decimal | None) -> Decimal:
    """Whole units for a count unit, else the item's precision (≤ 4); then a multiple of MOQ."""
    if qty <= 0:
        return ZERO
    base = item.base_unit if item.base_unit_id is not None else None
    count = base is None or base.dimension == "count"
    places = 0 if count else min(int(item.quantity_precision or PO_PLACES), PO_PLACES)
    rounded = qty.quantize(Decimal(1).scaleb(-places), rounding=ROUND_CEILING)
    if moq is not None and moq > 0:
        packs = math.ceil(rounded / moq)
        rounded = moq * packs
    return rounded.normalize() if rounded == rounded.to_integral() else rounded


def _preferred(organisation: Any, item_ids: Sequence[int]) -> dict[int, Any]:
    from numo9.items.models import ItemSupplier

    return {
        int(link.item_id): link
        for link in ItemSupplier._base_manager.filter(
            organisation_id=organisation.pk,
            item_id__in=list(item_ids),
            preferred=True,
            deleted_at__isnull=True,
        ).select_related("supplier")
    }


def unit_cost_for(item: Any, link: Any) -> Decimal | None:
    if link is not None and link.last_cost is not None and (link.currency or "") == PO_CURRENCY:
        return Decimal(link.last_cost)
    return Decimal(item.purchase_price) if item.purchase_price is not None else None


def build(rule: ReorderRule, level: StockLevel | None, on_order: Decimal, link: Any) -> Suggestion:
    """The suggestion of one rule (module docstring)."""
    item = rule.item
    on_hand = Decimal(level.qty_on_hand) if level is not None else ZERO
    reserved = Decimal(level.qty_reserved) if level is not None else ZERO
    compared = compared_qty(level, rule.alert_on)
    point = Decimal(rule.reorder_point)
    eoq: Decimal | None = None
    status = "off"
    reorder = Decimal(rule.reorder_qty)
    detail: Any = None
    versions: dict[str, Any] = {}
    message = ""
    if rule.use_eoq:
        answer = _eoq_provider(rule)
        if answer is None or isinstance(answer, Decimal | int):
            eoq = Decimal(answer) if answer is not None else None
            status = "used" if eoq is not None and eoq > 0 else "unavailable"
            if status == "used":
                assert eoq is not None  # noqa: S101 — checked above
                reorder = eoq
        else:  # the H-11 engine's result
            detail, versions = answer, dict(answer.versions)
            if answer.ok and answer.eoq_raw is not None:
                status, eoq, reorder = "used", answer.eoq, Decimal(answer.eoq_raw)
            else:
                status, message = "withheld", answer.message
    base = reorder
    if rule.max_level is not None:
        base = max(reorder, Decimal(rule.max_level) - (on_hand + on_order))
    covered = compared + on_order >= point
    moq = Decimal(link.min_order_qty) if link is not None and link.min_order_qty else None
    qty = ZERO if covered else round_up(base, item, moq)
    return Suggestion(
        rule=rule,
        item=item,
        location=rule.location,
        on_hand=on_hand,
        reserved=reserved,
        compared=compared,
        on_order=on_order,
        reorder_point=point,
        reorder_qty=Decimal(rule.reorder_qty),
        max_level=Decimal(rule.max_level) if rule.max_level is not None else None,
        eoq=eoq,
        eoq_status=status,
        base_qty=max(base, ZERO),
        moq=moq,
        qty=qty,
        below=compared < point,
        covered=covered,
        supplier=link.supplier if link is not None else None,
        supplier_link=link,
        unit_cost=unit_cost_for(item, link),
        eoq_detail=detail,
        formula_versions=versions,
        eoq_message=message,
    )


def suggest(
    organisation: Any, *, location: Any = None, include_all: bool = False
) -> list[Suggestion]:
    """The suggestions of the organisation (module docstring), by item code then location."""
    from .locations import default_location

    with org_context(organisation):
        rules = list(
            ReorderRule._base_manager.filter(
                organisation_id=organisation.pk,
                deleted_at__isnull=True,
                reorder_point__gt=0,
                item__deleted_at__isnull=True,
                item__status="active",
                item__is_tracked=True,
                location__deleted_at__isnull=True,
            )
            .select_related("item", "item__base_unit", "location")
            .order_by("item__code", "location__code", "pk")
        )
        if location is not None:
            rules = [r for r in rules if r.location_id == location.pk]
        item_ids = sorted({r.item_id for r in rules})
        levels = {
            (lvl.item_id, lvl.location_id): lvl
            for lvl in StockLevel._base_manager.filter(
                organisation_id=organisation.pk, item_id__in=item_ids
            )
        }
        ordered = on_order_by_item(organisation, item_ids)
        receiving = default_location(organisation)
        links = _preferred(organisation, item_ids)
        found: list[Suggestion] = []
        with eoq_scope(organisation):  # one EOQ engine for the whole list (H-11)
            for rule in rules:
                on_order = (
                    ordered.get(rule.item_id, ZERO) if rule.location_id == receiving.pk else ZERO
                )
                made = build(
                    rule,
                    levels.get((rule.item_id, rule.location_id)),
                    on_order,
                    links.get(rule.item_id),
                )
                if made.below or include_all:
                    found.append(made)
        return found


def grouped(suggestions: Sequence[Suggestion]) -> list[SupplierGroup]:
    """By preferred supplier (display name), the suggestions without one last."""
    groups: dict[Any, SupplierGroup] = {}
    for suggestion in suggestions:
        key = suggestion.supplier.pk if suggestion.supplier is not None else None
        groups.setdefault(key, SupplierGroup(suggestion.supplier)).suggestions.append(suggestion)
    return sorted(
        groups.values(),
        key=lambda g: (g.supplier is None, str(g.supplier.display_name if g.supplier else "")),
    )


def suggestion_count(organisation: Any) -> int:
    """Rules below their point that still need ordering (the menu badge)."""
    return sum(1 for s in suggest(organisation) if s.qty > 0)


__all__ = [
    "Suggestion",
    "SupplierGroup",
    "grouped",
    "on_order_by_item",
    "round_up",
    "eoq_scope",
    "set_eoq_provider",
    "suggest",
    "suggestion_count",
]
