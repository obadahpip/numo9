"""Line helpers (D-01-T02): item defaults flowing into a document line; units (H-02-T08).

``apply_item(line, item, side)`` sets ``line.item`` and copies the item's defaults the line
doesn't have yet — description (else the item's name), unit price and account for the side
(``sales`` or ``purchase``). The tax code is not copied here: the item's tax key is the item step
of the place-of-supply precedence (G-02, ``numo9.tax.supply_context``), resolved per document
date. Values the person already typed are kept unless ``replace`` (picking another item replaces
what the previous item filled in).

``apply_units(line)`` (H-02-T08) is the line calculation hook every document line runs on save
(``DocumentLineBase.save``): for a line with an item held in a base unit, the entered unit
defaults to the item's sales or purchase unit (else its base unit), the ``UnitConverter`` finds
the factor to the base unit, and the line gets

- ``base_qty`` = entered quantity × factor, rounded half up to the item's quantity precision,
  with ``base_qty_residual`` = exact − rounded (2 box of 12 → 24 ea, residual 0);
- ``base_unit_price`` = price per entered unit ÷ factor, to 6 decimals (60.00 / box → 5.00 / ea):
  the per-base price on sales lines and cost on purchase lines.

The line's money is unchanged — net = quantity × unit price in the entered unit. A unit with no
path to the base unit is refused (``inventory.unit.no_conversion``, naming both units and where
to add the conversion). Lines without an item (or an item without a base unit) keep the unit
picked as a label and have no base quantity. ``fractional_base_warning`` flags a fractional base
quantity for a count-based item ("2.5 ea"), never blocking.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

SALES = "sales"
PURCHASE = "purchase"


def apply_item(line: Any, item: Any, side: str, *, replace: bool = False) -> Any:
    if side not in (SALES, PURCHASE):
        raise ValueError(f"Unknown side {side!r}.")
    line.item = item
    if item is None:
        return line
    if replace or not line.description:
        line.description = item.description or item.name
    price = item.default_price(side)
    if price is not None and (replace or not line.unit_price):
        line.unit_price = price
    account = item.sales_account if side == SALES else item.purchase_account
    if account is not None and (replace or line.account_id is None):
        line.account = account
    return line


#: Decimals of the stored price per base unit.
BASE_PRICE_PLACES = 6
#: The fields ``apply_units`` reads and writes (``DocumentLineBase.save`` with update_fields).
UNIT_INPUTS = frozenset({"item", "entered_unit", "quantity", "unit_price"})
UNIT_OUTPUTS = ("entered_unit", "base_qty", "base_qty_residual", "base_unit_price")


def side_of(line: Any) -> str:
    """``sales`` or ``purchase``: the app of the line's model."""
    return PURCHASE if line._meta.app_label == "purchases" else SALES


def default_unit(item: Any, side: str) -> Any:
    """The unit a new line of ``item`` starts in: the side's unit, else the base unit."""
    unit = item.sales_unit if side == SALES else item.purchase_unit
    return unit if unit is not None and unit.deleted_at is None else item.base_unit


def apply_units(line: Any, converter: Any = None) -> Any:
    """Compute the line's base quantity, residual and per-base price (module docstring)."""
    from numo9.items.units import UnitConverter, UnitError, base_quantity

    item: Any = line.item if line.item_id is not None else None
    base = item.base_unit if item is not None and item.base_unit_id is not None else None
    if base is None:
        line.base_qty = None
        line.base_qty_residual = Decimal("0")
        line.base_unit_price = None
        return line
    if line.entered_unit_id is None:
        line.entered_unit = default_unit(item, side_of(line))
    unit = line.entered_unit
    try:
        conversion = (converter or UnitConverter(line.organisation_id, item)).convert(unit, base)
    except UnitError as error:
        raise ValidationError(
            {"entered_unit": [ValidationError(error.message, code=error.code)]}
        ) from error
    places = int(item.quantity_precision)
    line.base_qty, line.base_qty_residual = base_quantity(line.quantity, conversion.ratio, places)
    line.base_unit_price = per_base_price(Decimal(line.unit_price), conversion.ratio)
    return line


def per_base_price(price: Decimal, ratio: Fraction) -> Decimal:
    """The price per base unit: price per entered unit ÷ (base units per entered unit)."""
    from numo9.items.units import to_decimal

    exact = Fraction(price) / ratio
    return to_decimal(exact, 40).quantize(
        Decimal(1).scaleb(-BASE_PRICE_PLACES), rounding=ROUND_HALF_UP
    )


def fractional_base_warning(line: Any) -> str | None:
    """A gentle flag when a count-based item ("ea") gets a fractional base quantity."""
    item = line.item if line.item_id is not None else None
    if item is None or item.base_unit_id is None or line.base_qty is None:
        return None
    base = item.base_unit
    if base.dimension != "count" or Decimal(line.base_qty) == Decimal(line.base_qty).to_integral():
        return None
    return _("%(qty)s %(unit)s isn't a whole number of %(name)s. Review the quantity and unit.") % {
        "qty": f"{Decimal(line.base_qty).normalize():f}",
        "unit": base.code,
        "name": base.name.lower(),
    }
