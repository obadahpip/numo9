"""Shared helpers for the stock tests (H-03)."""

from __future__ import annotations

from typing import Any

from numo9.inventory.models import Location
from numo9.items.models import Item, ItemType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def location(org: Organisation, code: str, name: str, **fields: Any) -> Location:
    """Create and save a location (runs every save rule)."""
    with org_context(org):
        made = Location(organisation=org, code=code, name=name, **fields)
        made.save()
        return made


def tracked_item(org: Organisation, code: str = "CH-100", **fields: Any) -> Item:
    """Create and save a tracked stock item."""
    values: dict[str, Any] = {"name": "Oak dining chair", "type": ItemType.TRACKED, **fields}
    with org_context(org):
        made = Item(organisation=org, code=code, **values)
        made.save()
        return made


def box_of(org: Organisation, item: Item, factor: str = "12") -> Any:
    """The org's "box" unit with 1 box = ``factor`` of the item's base unit (each)."""
    from decimal import Decimal

    from numo9.items.models import Unit, UnitConversion

    with org_context(org):
        box = Unit.objects.get(code="box")
        UnitConversion(
            organisation=org,
            item=item,
            from_unit=box,
            to_unit=item.base_unit,
            factor=Decimal(factor),
        ).save()
        return box
