"""Stock level service (H-03-T05): the one way on hand changes.

``StockLevelService.apply(delta, item, location, as_of_date=None)`` adds ``delta`` (in the item's
base unit; negative for an issue) to the item's ``StockLevel`` at ``location`` and returns the row.
``apply_many(changes)`` does several at once (a transfer's out and in, a document's lines). Both
run in one transaction — the caller's, when there is one: the stock movement (H-04) and its level
change commit or roll back together.

Rules:

- **Row lock.** Each level row is read with ``SELECT … FOR UPDATE`` (created first when missing,
  ``INSERT … ON CONFLICT DO NOTHING``), so two issues of the last unit can't both pass. Rows are
  locked in a **consistent order** — item id, then location id — so two transactions touching the
  same rows in a different order (transfer A → B and B → A) never deadlock.
- **Negative check** on the locked row: an issue that would take on hand below zero raises
  ``InsufficientStock`` naming the quantity there and the location, unless back-ordering is allowed
  for the item (``Item.backorder_allowed``: its own setting, else the organisation default).
  Receipts are never refused.
- **As-of check for back-dated movements.** With ``as_of_date``, the issue must also fit at that
  date *and every later date*: an issue dated 3 Nov must not leave a 10 Nov issue short. The
  lowest on hand from a date onwards comes from the **as-of provider**
  (``set_as_of_provider``). Until stock movements exist (H-04-T02) there is no history, so the
  default ``CurrentLevelProvider`` answers with the locked row's current on hand (the fallback);
  the movement ledger plugs its own provider in (Σ movements up to each later date, H-03-T06). The
  provider is called while the row is locked.
- Only tracked items have stock; the location must be the item's organisation's and active;
  quantities have six decimals at most (``QTY_PLACES``).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import QTY_PLACES, InventoryError, Location, StockLevel

ZERO = Decimal(0)
_QUANTUM = Decimal(1).scaleb(-QTY_PLACES)


def format_qty(value: Decimal) -> str:
    """6.000000 → "6", 2.500000 → "2.5", 12345 → "12,345"."""
    normal = Decimal(value).normalize()
    places = max(0, -int(normal.as_tuple().exponent))
    return f"{normal:,.{places}f}"


def _date_label(day: dt.date) -> str:
    return f"{day.day} {day.strftime('%b %Y')}"


def item_label(item: Any) -> str:
    """How messages name an item: "SKU CH-100" when it has a SKU, else its code."""
    return _("SKU %(sku)s") % {"sku": item.sku} if item.sku else str(item.code)


class InsufficientStock(InventoryError):
    """An issue beyond what is on hand at the location (H-03-T05) — HTTP 409 in the API.

    ``on_hand`` is the quantity there (at ``on_date`` for a back-dated issue), ``requested`` the
    quantity asked for, both in the item's base unit."""

    status_code = 409

    def __init__(
        self,
        item: Any,
        location: Location,
        on_hand: Decimal,
        requested: Decimal,
        *,
        as_of: dt.date | None = None,
        on_date: dt.date | None = None,
    ) -> None:
        shown = max(on_hand, ZERO)
        params = {
            "qty": format_qty(shown),
            "item": item_label(item),
            "location": location.name,
            "requested": format_qty(requested),
        }
        if on_date is not None and as_of is not None:
            message = _(
                "On %(date)s only %(qty)s units of %(item)s are in %(location)s, so an issue of "
                "%(requested)s dated %(as_of)s would leave it short. Date the issue later, "
                "reduce the quantity to %(qty)s, or record the receipt first."
            ) % {**params, "date": _date_label(on_date), "as_of": _date_label(as_of)}
            code = "inventory.stock.insufficient_as_of"
        elif shown > 0:
            message = (
                _(
                    "Only %(qty)s units of %(item)s are in %(location)s. Reduce the quantity to "
                    "%(qty)s, choose another location, or turn on back-ordering for this item."
                )
                % params
            )
            code = "inventory.stock.insufficient"
        else:
            message = (
                _(
                    "No units of %(item)s are in %(location)s. Choose another location, or turn "
                    "on back-ordering for this item."
                )
                % params
            )
            code = "inventory.stock.insufficient"
        super().__init__(message, code=code)
        self.item = item
        self.location = location
        self.on_hand = on_hand
        self.requested = requested
        self.as_of = as_of
        self.on_date = on_date


# ---- as-of provider ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LowestOnHand:
    """The lowest on hand of an item at a location on a date or later, and the date it occurs."""

    qty: Decimal
    on: dt.date


class AsOfProvider(Protocol):
    """Answers the back-dated check: the lowest on hand of ``level``'s item at its location on
    ``as_of_date`` or any later date, **before** the change being checked. Called while the level
    row is locked, inside the change's transaction."""

    def lowest_on_hand_from(self, level: StockLevel, as_of_date: dt.date) -> LowestOnHand: ...


class CurrentLevelProvider:
    """The fallback until stock movements exist (H-04-T02): with no history, on hand at any date
    is the current level."""

    def lowest_on_hand_from(self, level: StockLevel, as_of_date: dt.date) -> LowestOnHand:
        return LowestOnHand(Decimal(level.qty_on_hand), as_of_date)


_provider: AsOfProvider = CurrentLevelProvider()


def as_of_provider() -> AsOfProvider:
    return _provider


def set_as_of_provider(provider: AsOfProvider) -> AsOfProvider:
    """Install the provider of the back-dated check (the movement ledger, H-03-T06); returns
    the previous one."""
    global _provider
    previous, _provider = _provider, provider
    return previous


@contextmanager
def using_as_of_provider(provider: AsOfProvider) -> Iterator[AsOfProvider]:
    previous = set_as_of_provider(provider)
    try:
        yield provider
    finally:
        set_as_of_provider(previous)


# ---- the service ------------------------------------------------------------------------------


@dataclass(frozen=True)
class StockChange:
    """One change of on hand: ``delta`` (base unit, negative for an issue) of ``item`` at
    ``location``, dated ``as_of_date`` when the movement has a date (back-dated check)."""

    item: Any
    location: Location
    delta: Decimal
    as_of_date: dt.date | None = None

    @property
    def lock_key(self) -> tuple[int, int]:
        return (int(self.item.pk), int(self.location.pk))


def _quantity(value: Any) -> Decimal:
    try:
        qty = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        qty = Decimal("NaN")
    if not qty.is_finite():
        raise InventoryError(_("Enter a quantity as a number."), code="inventory.stock.quantity")
    if qty != qty.quantize(_QUANTUM):
        raise InventoryError(
            _("Use at most %(places)s decimals for a stock quantity.") % {"places": QTY_PLACES},
            code="inventory.stock.quantity_precision",
        )
    return qty


def _check(change: StockChange) -> None:
    item, location = change.item, change.location
    if not item.is_tracked:
        raise InventoryError(
            _("%(item)s isn't tracked stock: services and untracked items never change stock.")
            % {"item": item.code},
            code="inventory.stock.not_tracked",
        )
    if location.organisation_id != item.organisation_id or location.deleted_at is not None:
        raise InventoryError(
            _("Choose a location of this organisation."), code="inventory.stock.location"
        )
    if location.is_archived:
        raise InventoryError(
            _("%(location)s is archived: choose an active location, or restore it first.")
            % {"location": location.name},
            code="inventory.stock.location_archived",
        )


def _locked_level(change: StockChange) -> StockLevel:
    item, location = change.item, change.location
    rows = StockLevel._base_manager.select_for_update().filter(
        item_id=item.pk, location_id=location.pk
    )
    level = rows.first()
    if level is None:
        StockLevel._base_manager.bulk_create(
            [StockLevel(organisation_id=item.organisation_id, item=item, location=location)],
            ignore_conflicts=True,  # made by a concurrent change: lock that row instead
        )
        level = rows.get()
    level.item = item
    level.location = location
    return level


#: Called with (organisation, [(item id, location id), …]) after every ``apply_many``, inside its
#: transaction (H-07-T03: the low-stock evaluator schedules itself on commit).
LevelObserver = Callable[[Any, list[tuple[int, int]]], None]
_observers: list[LevelObserver] = []


def add_level_observer(observer: LevelObserver) -> None:
    if observer not in _observers:
        _observers.append(observer)


class StockLevelService:
    """See the module docstring."""

    @staticmethod
    def apply(
        delta: Decimal | int | str,
        item: Any,
        location: Location,
        as_of_date: dt.date | None = None,
    ) -> StockLevel:
        """Add ``delta`` to the item's on hand at ``location``; returns the updated row."""
        return StockLevelService.apply_many(
            [StockChange(item, location, _quantity(delta), as_of_date)]
        )[0]

    @staticmethod
    def apply_many(changes: Iterable[StockChange]) -> list[StockLevel]:
        """Apply several changes in one transaction, locking rows in (item id, location id)
        order; returns the updated rows in the order given."""
        given = [StockChange(c.item, c.location, _quantity(c.delta), c.as_of_date) for c in changes]
        if not given:
            return []
        organisations = {c.item.organisation_id for c in given}
        if len(organisations) != 1:
            raise InventoryError(
                _("A stock change belongs to one organisation."), code="inventory.stock.mixed"
            )
        for change in given:
            _check(change)
        organisation = given[0].item.organisation
        results: dict[int, StockLevel] = {}
        order = sorted(range(len(given)), key=lambda i: given[i].lock_key)
        with org_context(organisation), transaction.atomic():
            for index in order:
                results[index] = StockLevelService._apply_locked(given[index])
            changed = sorted({c.lock_key for c in given if c.delta != 0})
            if changed:
                for observer in list(_observers):
                    observer(organisation, changed)
        return [results[i] for i in range(len(given))]

    @staticmethod
    def _apply_locked(change: StockChange) -> StockLevel:
        level = _locked_level(change)
        on_hand = Decimal(level.qty_on_hand)
        if change.delta < 0 and not change.item.backorder_allowed:
            requested = -change.delta
            if on_hand + change.delta < 0:
                raise InsufficientStock(change.item, change.location, on_hand, requested)
            if change.as_of_date is not None:
                lowest = as_of_provider().lowest_on_hand_from(level, change.as_of_date)
                if lowest.qty + change.delta < 0:
                    raise InsufficientStock(
                        change.item,
                        change.location,
                        lowest.qty,
                        requested,
                        as_of=change.as_of_date,
                        on_date=lowest.on,
                    )
        if change.delta != 0:
            level.qty_on_hand = on_hand + change.delta
            level.save(update_fields=["qty_on_hand", "updated_at"])
        return level
