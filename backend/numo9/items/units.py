"""Unit conversion (H-02-T05): how many of one unit make another, for an item or globally.

``UnitConverter(organisation, item)`` loads the item's conversions and the organisation's global
ones (live rows only) as a graph whose edges go both ways: ``1 box = 12 ea`` also says
``1 ea = 1/12 box``. ``convert(source, target)`` returns a ``Conversion`` — the exact ratio (a
``Fraction``, so a → b → a is exactly 1), its ``factor`` as a ``Decimal``, and the ``path`` of
units followed (``case → box → ea``) with each step's factor.

Search order (the H-02 rules):

1. the same unit → factor 1, path of one unit;
2. a path using **only the item's conversions** (shortest first);
3. else a path over the item's and the global conversions, the item's tried first at each step.
   A global conversion of a pair the item defines itself (either way round) is ignored: the
   item's factor wins.

Cycle detection: following edges from the source, every unit reached gets one ratio to the
source; reaching a unit again through a different ratio means a loop with different factors
(box → case → box where 1 case = 2 box but 1 box = 0.4 case): ``ConversionLoop``
(``inventory.conversion.loop``). Loops whose factors agree (redundant conversions, within
``LOOP_TOLERANCE`` because 1/12 is stored as 0.083333) are fine. ``check_loops`` runs the same
test for a conversion about to be saved, so the model refuses one that would close such a loop.

No path: ``NoConversion`` (``inventory.unit.no_conversion``) whose message names both units and
says where to add the conversion (§3.5).

``base_quantity(qty, ratio, places)`` rounds ``qty × ratio`` half up to ``places`` decimals and
returns the rounding residual (exact − rounded) that document lines keep (H-02-T08).
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction
from typing import Any

from django.utils.translation import gettext as _

#: Two ratios of one loop agree when they differ by less than this (relative): factors are
#: stored with 6 decimals, so an inverse such as 1/12 = 0.083333 is off by about 4 × 10⁻⁶.
LOOP_TOLERANCE = Fraction(1, 10**5)
#: Digits of a ``Decimal`` factor computed from an exact ratio.
FACTOR_DIGITS = 28


class UnitError(Exception):
    """A conversion that can't be made: ``code`` and a plain ``message`` for the API."""

    code = "inventory.unit.error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NoConversion(UnitError):
    code = "inventory.unit.no_conversion"


class ConversionLoop(UnitError):
    code = "inventory.conversion.loop"


@dataclass(frozen=True)
class Edge:
    """One direction of a stored conversion: 1 ``source`` = ``ratio`` ``target``."""

    source: Any
    target: Any
    ratio: Fraction
    item_specific: bool
    conversion_id: int | None
    inverse: bool = False


@dataclass(frozen=True)
class Step:
    source: Any
    target: Any
    ratio: Fraction
    item_specific: bool

    @property
    def factor(self) -> Decimal:
        return to_decimal(self.ratio)


@dataclass(frozen=True)
class Conversion:
    """1 ``source`` = ``factor`` ``target``, found along ``path``."""

    source: Any
    target: Any
    ratio: Fraction
    path: tuple[Any, ...]
    steps: tuple[Step, ...]

    @property
    def factor(self) -> Decimal:
        return to_decimal(self.ratio)

    def convert(self, quantity: Decimal | int | str) -> Fraction:
        """The exact quantity in the target unit."""
        return Fraction(Decimal(str(quantity))) * self.ratio

    @property
    def path_codes(self) -> list[str]:
        return [unit.code for unit in self.path]


def to_decimal(ratio: Fraction, digits: int = FACTOR_DIGITS) -> Decimal:
    with localcontext() as context:
        context.prec = digits
        return (Decimal(ratio.numerator) / Decimal(ratio.denominator)).normalize()


def base_quantity(
    quantity: Decimal | int | str, ratio: Fraction, places: int
) -> tuple[Decimal, Decimal]:
    """``quantity × ratio`` rounded half up to ``places`` decimals, and the residual (exact −
    rounded, to 12 decimals) that keeps the rounding visible."""
    exact = Fraction(Decimal(str(quantity))) * ratio
    exact_decimal = to_decimal(exact, 40)
    rounded = exact_decimal.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    residual = to_decimal(exact - Fraction(rounded), 40).quantize(
        Decimal(1).scaleb(-12), rounding=ROUND_HALF_UP
    )
    return rounded, residual


def _agree(a: Fraction, b: Fraction) -> bool:
    return abs(a - b) <= LOOP_TOLERANCE * max(abs(a), abs(b))


def _no_path_message(source: Any, target: Any, item: Any) -> str:
    if item is not None:
        return _(
            "Numo9 doesn't know how many %(to)s are in a %(from)s for %(item)s. Add the "
            "conversion under the item's Units (for example 1 %(from)s = 12 %(to)s)."
        ) % {"from": source.code, "to": target.code, "item": f"{item.code} {item.name}"}
    return _(
        "Numo9 doesn't know how many %(to)s are in a %(from)s. Add a conversion for all items "
        "under Units, or under the item."
    ) % {"from": source.code, "to": target.code}


def _loop_message(path: Sequence[Any]) -> str:
    return _(
        "%(path)s loops back with a different factor. Change or remove one of these conversions "
        "so every path gives the same answer."
    ) % {"path": " → ".join(unit.code for unit in path)}


class UnitConverter:
    """Conversions of one organisation, for one item (or global only when ``item`` is None)."""

    def __init__(
        self,
        organisation: Any,
        item: Any = None,
        conversions: Iterable[Any] | None = None,
    ) -> None:
        from .models import UnitConversion

        self.organisation_id = getattr(organisation, "pk", organisation)
        self.item = item
        if conversions is None:
            query = UnitConversion._base_manager.filter(
                organisation_id=self.organisation_id, deleted_at__isnull=True
            ).select_related("from_unit", "to_unit")
            if item is not None and item.pk is not None:
                from django.db.models import Q

                query = query.filter(Q(item__isnull=True) | Q(item_id=item.pk))
            else:
                query = query.filter(item__isnull=True)
            conversions = list(query.order_by("pk"))
        self._edges = self._build(list(conversions))

    def _build(self, conversions: list[Any]) -> dict[int, list[Edge]]:
        item_pairs = {
            frozenset((c.from_unit_id, c.to_unit_id)) for c in conversions if c.item_id is not None
        }
        edges: dict[int, list[Edge]] = {}
        for conversion in conversions:
            specific = conversion.item_id is not None
            if not specific and frozenset((conversion.from_unit_id, conversion.to_unit_id)) in (
                item_pairs
            ):
                continue  # the item's own factor for this pair wins
            ratio = Fraction(Decimal(conversion.factor))
            if ratio <= 0:
                continue
            source, target = conversion.from_unit, conversion.to_unit
            edges.setdefault(source.pk, []).append(
                Edge(source, target, ratio, specific, conversion.pk)
            )
            edges.setdefault(target.pk, []).append(
                Edge(target, source, 1 / ratio, specific, conversion.pk, inverse=True)
            )
        for found in edges.values():
            found.sort(key=lambda e: (not e.item_specific, e.inverse, e.conversion_id or 0))
        return edges

    # ---- search ------------------------------------------------------------------------------

    def _search(self, source: Any, item_only: bool) -> dict[int, tuple[Fraction, Edge | None]]:
        """Breadth-first from ``source``: each reachable unit's ratio (1 source = ratio unit)
        and the edge it was reached by. Raises ``ConversionLoop`` on a loop whose factors
        disagree."""
        reached: dict[int, tuple[Fraction, Edge | None]] = {source.pk: (Fraction(1), None)}
        queue = deque([source.pk])
        while queue:
            current = queue.popleft()
            ratio = reached[current][0]
            for edge in self._edges.get(current, ()):
                if item_only and not edge.item_specific:
                    continue
                candidate = ratio * edge.ratio
                known = reached.get(edge.target.pk)
                if known is None:
                    reached[edge.target.pk] = (candidate, edge)
                    queue.append(edge.target.pk)
                elif not _agree(known[0], candidate):
                    there = self._path(reached, source, edge.target)[0]
                    here = self._path(reached, source, edge.source)[0]
                    # target ← … ← source → … → edge.source → target
                    raise ConversionLoop(_loop_message([*reversed(there), *here[1:], edge.target]))
        return reached

    @staticmethod
    def _path(
        reached: dict[int, tuple[Fraction, Edge | None]], source: Any, target: Any
    ) -> tuple[tuple[Any, ...], tuple[Step, ...]]:
        steps: list[Step] = []
        current = target.pk
        while current != source.pk:
            edge = reached[current][1]
            if edge is None:  # pragma: no cover - every reached unit but the source has one
                break
            steps.append(Step(edge.source, edge.target, edge.ratio, edge.item_specific))
            current = edge.source.pk
        steps.reverse()
        path = (source, *(step.target for step in steps))
        return path, tuple(steps)

    def convert(self, source: Any, target: Any) -> Conversion:
        """1 ``source`` = factor ``target``; raises ``NoConversion`` or ``ConversionLoop``."""
        if source.pk == target.pk:
            return Conversion(source, target, Fraction(1), (source,), ())
        for item_only in (True, False):
            if item_only and self.item is None:
                continue
            reached = self._search(source, item_only)
            if target.pk in reached:
                path, steps = self._path(reached, source, target)
                return Conversion(source, target, reached[target.pk][0], path, steps)
        raise NoConversion(_no_path_message(source, target, self.item))

    def can_convert(self, source: Any, target: Any) -> bool:
        try:
            self.convert(source, target)
        except UnitError:
            return False
        return True

    def reachable(self, source: Any) -> dict[int, Fraction]:
        """Every unit ``source`` converts to, with its ratio (the grid's unit picker)."""
        return {pk: ratio for pk, (ratio, _edge) in self._search(source, False).items()}


def check_loops(conversion: Any) -> None:
    """Refuse a conversion (not yet saved, or being changed) that closes a loop with a different
    factor among the conversions it will be used with: for an item conversion, the item's and
    the global ones; for a global one, the global ones and every item's. Raises
    ``ConversionLoop``."""
    from .models import UnitConversion

    others = UnitConversion._base_manager.filter(
        organisation_id=conversion.organisation_id, deleted_at__isnull=True
    ).select_related("from_unit", "to_unit")
    if conversion.pk is not None:
        others = others.exclude(pk=conversion.pk)
    rows = list(others.order_by("pk"))
    if conversion.item_id is not None:
        scopes: list[Any] = [conversion.item_id]
    else:
        scopes = [None, *sorted({r.item_id for r in rows if r.item_id is not None})]
    for scope in scopes:
        relevant = [r for r in rows if r.item_id is None or r.item_id == scope]
        candidate = _Probe(conversion, conversion.item_id)
        converter = UnitConverter(conversion.organisation_id, None, [*relevant, candidate])
        converter._search(conversion.from_unit, False)


@dataclass
class _Probe:
    """The conversion being checked, as the converter sees a stored one."""

    conversion: Any
    item_id: int | None

    def __post_init__(self) -> None:
        self.pk = None
        self.from_unit = self.conversion.from_unit
        self.to_unit = self.conversion.to_unit
        self.from_unit_id = self.conversion.from_unit_id
        self.to_unit_id = self.conversion.to_unit_id
        self.factor = self.conversion.factor
