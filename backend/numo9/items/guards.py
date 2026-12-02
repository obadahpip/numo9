"""Item type-change guard (H-01-T09).

A tracked item with stock movements stays tracked: its movements value the stock and cost its
sales, and changing it to untracked goods or a service would leave that history without an item
that counts it. The change is refused (``inventory.item.type_locked``, HTTP 409 on the API) with
a message saying why and what to do instead — archive the item and create a new one of the other
type.

What counts as a movement is asked of ``MOVEMENT_PROBES``: functions ``probe(item) -> bool``.
Phase 1 registers goods receipts (E-01) of the item that are not reversed; H-04 adds its
``StockMovement`` table. Untracked → tracked, and any change for an item without movements, is
allowed.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.utils.translation import gettext as _

#: Each returns True when the item has stock movements.
MOVEMENT_PROBES: list[Callable[[Any], bool]] = []


def _goods_receipts(item: Any) -> bool:
    from numo9.purchases.models import GoodsReceiptLine

    return GoodsReceiptLine._base_manager.filter(
        po_line__item_id=item.pk, receipt__reversed_at__isnull=True
    ).exists()


MOVEMENT_PROBES.append(_goods_receipts)


def has_movements(item: Any) -> bool:
    return item.pk is not None and any(probe(item) for probe in MOVEMENT_PROBES)


class ItemTypeLocked(Exception):
    """The item's type can't change: ``code`` and ``message`` for the API's 409."""

    code = "inventory.item.type_locked"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def type_locked_message(item: Any) -> str:
    return _(
        "%(item)s has stock movements, so it stays tracked stock: Numo9 needs them to value "
        "its stock and cost its sales. Archive it instead, and add a new item of the other type."
    ) % {"item": f"{item.code} {item.name}"}


def check_type_change(item: Any, new_type: str) -> None:
    """Refuse tracked → other for an item with movements (raises ``ItemTypeLocked``)."""
    from .models import Item, ItemType

    if item.pk is None or new_type == ItemType.TRACKED:
        return
    stored = Item._base_manager.filter(pk=item.pk).values_list("type", flat=True).first()
    if stored == ItemType.TRACKED and has_movements(item):
        raise ItemTypeLocked(type_locked_message(item))


# ---- tracking mode (H-06-T02) -------------------------------------------------------------------
#
# An item's tracking (none / batch / serial) can't change once it has stock movements: the
# movements name batches or serial numbers (or none), and another mode would leave them wrong.
# What counts is asked of ``TRACKING_PROBES`` — the movement probes above, and the inventory app
# registers its ``StockMovement`` table (``numo9.inventory.apps``). Refused with
# ``inventory.item.tracking_locked`` (HTTP 409 on the API).

#: Each returns True when the item has stock movements that fix its tracking mode.
TRACKING_PROBES: list[Callable[[Any], bool]] = [has_movements]


class TrackingLocked(ItemTypeLocked):
    """The item's tracking mode can't change: ``code`` and ``message`` for the API's 409."""

    code = "inventory.item.tracking_locked"


def tracking_lock(item: Any) -> str | None:
    """Why the item's tracking mode can't change, or None when it can."""
    if item.pk is None or not any(probe(item) for probe in TRACKING_PROBES):
        return None
    return _(
        "%(item)s has stock movements, so its tracking can't change: the movements say which "
        "batches or serial numbers moved. Archive it instead, and add a new item with the "
        "tracking you need."
    ) % {"item": f"{item.code} {item.name}"}


def check_tracking_change(item: Any) -> None:
    """Refuse a new tracking mode for an item with movements (raises ``TrackingLocked``)."""
    from .models import Item

    if item.pk is None:
        return
    stored = Item._base_manager.filter(pk=item.pk).values_list("tracking_mode", flat=True).first()
    if stored is None or stored == item.tracking_mode:
        return
    reason = tracking_lock(item)
    if reason:
        raise TrackingLocked(reason)


# ---- units of measure (H-02-T09) ----------------------------------------------------------------
#
# Base-unit change guard: an item's base unit can't change once quantities have been recorded in
# it — stock movements (``MOVEMENT_PROBES``, where H-04 registers its ``StockMovement`` table) or
# document lines whose base quantity is in that unit (``BASE_UNIT_PROBES``). Changing it would
# restate those quantities. Refused with ``inventory.item.base_unit_locked`` (HTTP 409 on the API).
#
# Unit-in-use delete guard: a unit used by an item (base, purchase or sales unit) or entered on a
# document line can't be deleted (``inventory.unit.in_use``, HTTP 409) — the message names the
# unit and the counts. A unit used only by conversions can be: its conversions go with it.

#: Each returns how many document lines of the item have a base quantity (in its base unit).
BASE_UNIT_PROBES: list[Callable[[Any], int]] = []


def document_line_models() -> list[Any]:
    """Every concrete sales / purchase line model (``DocumentLineBase`` subclasses)."""
    from django.apps import apps

    from numo9.documents.models import DocumentLineBase

    return [
        model
        for model in apps.get_models()
        if issubclass(model, DocumentLineBase) and not model._meta.abstract
    ]


def _document_lines_in_base_unit(item: Any) -> int:
    return sum(
        model._base_manager.filter(item_id=item.pk, base_qty__isnull=False).count()
        for model in document_line_models()
    )


BASE_UNIT_PROBES.append(_document_lines_in_base_unit)


class BaseUnitLocked(ItemTypeLocked):
    """The item's base unit can't change: ``code`` and ``message`` for the API's 409."""

    code = "inventory.item.base_unit_locked"


def base_unit_lock(item: Any) -> str | None:
    """Why the item's base unit can't change, or None when it can."""
    if item.pk is None:
        return None
    name = f"{item.code} {item.name}"
    if has_movements(item):
        return _(
            "%(item)s has stock movements, so its base unit is locked: changing it would restate "
            "past quantities. Add a conversion instead, or archive the item and add a new one."
        ) % {"item": name}
    lines = sum(probe(item) for probe in BASE_UNIT_PROBES)
    if lines:
        return _(
            "%(item)s is on %(count)d document lines that hold their quantity in its base unit, "
            "so the base unit is locked. Add a conversion instead, or archive the item and add a "
            "new one."
        ) % {"item": name, "count": lines}
    return None


def check_base_unit_change(item: Any) -> None:
    """Refuse a new base unit for an item with movements or lines (raises ``BaseUnitLocked``)."""
    from .models import Item

    if item.pk is None:
        return
    stored = Item._base_manager.filter(pk=item.pk).values_list("base_unit_id", flat=True).first()
    if stored is None or stored == item.base_unit_id:
        return
    reason = base_unit_lock(item)
    if reason:
        raise BaseUnitLocked(reason)


class UnitInUse(Exception):
    code = "inventory.unit.in_use"

    def __init__(self, message: str, items: int, lines: int) -> None:
        super().__init__(message)
        self.message = message
        self.items = items
        self.lines = lines


def unit_usage(unit: Any) -> dict[str, int]:
    """How many live items and document lines use ``unit``, and how many conversions."""
    from django.db.models import Q

    from .models import Item, UnitConversion

    items = (
        Item._base_manager.filter(organisation_id=unit.organisation_id, deleted_at__isnull=True)
        .filter(Q(base_unit=unit) | Q(purchase_unit=unit) | Q(sales_unit=unit))
        .count()
    )
    lines = sum(
        model._base_manager.filter(entered_unit_id=unit.pk).count()
        for model in document_line_models()
    )
    conversions = (
        UnitConversion._base_manager.filter(deleted_at__isnull=True)
        .filter(Q(from_unit=unit) | Q(to_unit=unit))
        .count()
    )
    return {"items": items, "lines": lines, "conversions": conversions}


def delete_unit(unit: Any) -> None:
    """Soft-delete ``unit`` and its conversions, unless an item or a line uses it (raises
    ``UnitInUse``)."""
    from django.db import transaction
    from django.db.models import Q

    from .models import UnitConversion

    usage = unit_usage(unit)
    if usage["items"] or usage["lines"]:
        raise UnitInUse(
            _(
                "%(name)s can't be deleted: %(items)d items and %(lines)d document lines use it. "
                "Choose another unit on those items first; documents keep the unit they were "
                "entered in. You can still rename it."
            )
            % {"name": unit.name, "items": usage["items"], "lines": usage["lines"]},
            usage["items"],
            usage["lines"],
        )
    with transaction.atomic():
        for conversion in UnitConversion._base_manager.filter(deleted_at__isnull=True).filter(
            Q(from_unit=unit) | Q(to_unit=unit)
        ):
            conversion.soft_delete()
        unit.soft_delete()
