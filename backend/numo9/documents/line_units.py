"""Units on the document line APIs (H-02-T08): the ``unit`` a line is entered in and what the
lines hook computed from it, shared by every sales and purchase line API (invoices, quotes,
credit notes, recurring invoices and invoice revisions; bills, purchase orders, supplier credits
and recurring bills).

- ``resolve_units(lines)`` — each line dict (after the API resolved ``item`` to a record) has
  ``unit`` (a unit's public id or None) replaced by the ``Unit``; an unknown unit, or one with no
  path to the item's base unit, is refused on its line (``{"lines": {n: {"unit": [message]}}}``,
  the no-path message naming both units and where to add the conversion). No unit: the line
  takes the item's sales / purchase unit, else its base unit, when saved.
- ``unit_row(line)`` — the fields a line row adds: ``unit`` (id, code), ``base_qty``,
  ``base_unit`` (id, code), ``base_unit_price``, ``base_qty_residual`` and ``unit_warning`` (a
  fractional base quantity for a count-based item, never blocking).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _
from rest_framework import serializers

from .lines import fractional_base_warning


def resolve_units(lines: list[dict[str, Any]], side: str) -> None:
    from numo9.items.models import Unit
    from numo9.items.units import UnitConverter, UnitError

    from .lines import default_unit

    wanted = {line.get("unit") for line in lines if line.get("unit")}
    units = {
        u.public_id: u for u in Unit.objects.filter(public_id__in=wanted, deleted_at__isnull=True)
    }
    converters: dict[int, Any] = {}
    errors: dict[str, Any] = {}
    for number, line in enumerate(lines):
        ref = line.get("unit")
        unit = units.get(ref) if ref else None
        if ref and unit is None:
            errors[str(number)] = {"unit": [_("That unit doesn't exist.")]}
            continue
        if "unit" in line:
            line["unit"] = unit
        item = line.get("item")
        if item is None or item.base_unit_id is None:
            continue
        chosen = unit or default_unit(item, side)
        converter = converters.get(item.pk)
        if converter is None:
            converter = converters[item.pk] = UnitConverter(item.organisation_id, item)
        try:
            converter.convert(chosen, item.base_unit)
        except UnitError as error:
            errors[str(number)] = {
                "unit": [serializers.ErrorDetail(error.message, code=error.code)]
            }
    if errors:
        raise serializers.ValidationError({"lines": errors})


def _number(value: Any, places: int | None = None) -> str | None:
    if value is None:
        return None
    number = Decimal(value)
    if places is not None:
        return f"{number:.{places}f}"
    return f"{number.normalize():f}"


def _unit(unit: Any) -> dict[str, Any] | None:
    if unit is None:
        return None
    return {"id": str(unit.public_id), "code": unit.code, "name": unit.name}


def unit_row(line: Any) -> dict[str, Any]:
    item = line.item if line.item_id is not None else None
    base = item.base_unit if item is not None and item.base_unit_id is not None else None
    return {
        "unit": _unit(line.entered_unit if line.entered_unit_id is not None else None),
        "base_qty": _number(line.base_qty),
        "base_unit": _unit(base) if line.base_qty is not None else None,
        "base_unit_price": _number(line.base_unit_price, 6),
        "base_qty_residual": _number(line.base_qty_residual),
        "unit_warning": fractional_base_warning(line),
    }
