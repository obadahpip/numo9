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
