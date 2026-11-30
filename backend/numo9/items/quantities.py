"""Quantity parser (H-02-T06): what a person types in a quantity cell → (quantity, unit).

``"2 box"``, ``"2bx"``, ``"2 boxes"`` → (2, box); ``"24"`` → (24, no unit: the line's unit stays);
``"1,500 g"`` → (1500, g); ``"2.5L"`` → (2.5, L); ``"-1 ea"`` (a credit) → (−1, ea).

A unit is recognised, case ignored, by (in this order):

1. its **code** (``box``, ``kg``, ``mL``) — codes are unique in the organisation;
2. a built-in **alias** of a default unit (``UNIT_ALIASES``: ``bx`` → box, ``cs`` → case,
   ``pcs`` → ea, ``hr`` → h…);
3. its **name** in any language, singular or with a plural "s"/"es" (``Box``, ``boxes``,
   ``Litre``, ``litres``).

The first unit that claims a token keeps it, so a custom unit whose code is ``pc`` wins over the
alias of ``ea``. An unknown unit is refused (``inventory.quantity.unknown_unit``: the cell keeps the
text and flags it, as the H-02 wireframes say); text that isn't a number followed by an optional
unit is ``inventory.quantity.invalid``. Quantities keep up to 4 decimals (the lines' precision).

``aliases_of(unit)`` lists every token that names a unit; the units API sends them so the grid
parses exactly as this module does (fixtures shared in ``tests/fixtures/items``).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from django.utils.translation import gettext as _

from .units import UnitError

#: Decimals a typed quantity may have (``DocumentLineBase.quantity``).
QUANTITY_PLACES = 4

#: Short forms of the default units (``DEFAULT_UNITS`` codes). Names and their plurals are
#: recognised without being listed here.
UNIT_ALIASES: dict[str, tuple[str, ...]] = {
    "ea": ("each", "pc", "pcs", "piece", "pieces", "u", "unit", "units"),
    "box": ("bx", "bxs"),
    "case": ("cs", "cse"),
    "dz": ("doz", "dzn"),
    "pk": ("pkg", "pkt"),
    "pr": ("prs",),
    "kg": ("kgs", "kilo", "kilos"),
    "g": ("gr", "grs"),
    "L": ("l", "lt", "ltr", "liter", "liters"),
    "mL": ("ml", "milliliter", "milliliters"),
    "m": ("mtr", "meter", "meters"),
    "cm": ("centimeter", "centimeters"),
    "h": ("hr", "hrs"),
    "min": ("mins",),
}

_NUMBER = r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?"
_PATTERN = re.compile(rf"^\s*(?P<number>{_NUMBER})\s*(?P<unit>[^\W\d_][^\s]*)?\s*$")


class QuantityError(UnitError):
    code = "inventory.quantity.invalid"


class UnknownUnit(QuantityError):
    code = "inventory.quantity.unknown_unit"

    def __init__(self, message: str, typed: str) -> None:
        super().__init__(message)
        self.typed = typed


@dataclass(frozen=True)
class ParsedQuantity:
    quantity: Decimal
    #: The unit recognised, None when only a number was typed.
    unit: Any
    #: The unit as typed ("bx"), "" when none.
    unit_text: str = ""


def _plurals(name: str) -> set[str]:
    lowered = name.lower()
    return {lowered, f"{lowered}s", f"{lowered}es"}


def aliases_of(unit: Any) -> list[str]:
    """Every lower-case token, besides the code, that names ``unit``: the built-in aliases of a
    default unit and the names (with plurals) in every language."""
    tokens: set[str] = set()
    if getattr(unit, "is_system", False) or unit.code in UNIT_ALIASES:
        tokens.update(alias.lower() for alias in UNIT_ALIASES.get(unit.code, ()))
    for name in (getattr(unit, "name_i18n", None) or {}).values():
        if name:
            tokens.update(_plurals(str(name)))
    tokens.discard(unit.code.lower())
    return sorted(tokens)


class QuantityParser:
    """Parses quantities against a set of units (the organisation's live units)."""

    def __init__(self, units: Iterable[Any]) -> None:
        ordered = list(units)
        self._lookup: dict[str, Any] = {}
        # Codes first, then aliases and names: the first unit to claim a token keeps it.
        for unit in ordered:
            self._lookup.setdefault(unit.code.lower(), unit)
        for unit in ordered:
            for token in aliases_of(unit):
                self._lookup.setdefault(token, unit)

    @classmethod
    def for_organisation(cls, organisation: Any) -> QuantityParser:
        from .models import Unit

        units = Unit._base_manager.filter(
            organisation_id=getattr(organisation, "pk", organisation), deleted_at__isnull=True
        ).order_by("-is_system", "dimension", "position", "pk")
        return cls(units)

    def find_unit(self, token: str) -> Any | None:
        return self._lookup.get(token.strip().lower())

    def parse(self, text: str) -> ParsedQuantity:
        match = _PATTERN.match(text or "")
        number = match.group("number") if match else ""
        if not match or not number or not any(ch.isdigit() for ch in number):
            raise QuantityError(
                _("Type a quantity such as 24, 2 box or 2bx.")
                if (text or "").strip()
                else _("Type a quantity.")
            )
        try:
            quantity = Decimal(number.replace(",", ""))
        except InvalidOperation:  # pragma: no cover - the pattern only lets numbers through
            raise QuantityError(_("Type a quantity such as 24, 2 box or 2bx.")) from None
        if quantity != quantity.quantize(Decimal(1).scaleb(-QUANTITY_PLACES)):
            raise QuantityError(
                _("Use at most %(places)d decimals in a quantity.") % {"places": QUANTITY_PLACES}
            )
        token = (match.group("unit") or "").strip()
        if not token:
            return ParsedQuantity(quantity, None, "")
        unit = self.find_unit(token)
        if unit is None:
            raise UnknownUnit(
                _(
                    "Numo9 doesn't know the unit “%(unit)s”. Pick a unit from the list, or add it "
                    "under Units."
                )
                % {"unit": token},
                token,
            )
        return ParsedQuantity(quantity, unit, token)


def parse_quantity(text: str, organisation: Any) -> ParsedQuantity:
    """Parse ``text`` against the organisation's live units."""
    return QuantityParser.for_organisation(organisation).parse(text)
