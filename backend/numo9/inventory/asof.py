"""As-of on hand (H-03-T06): on hand of an item at a location on a date is the **sum of its stock
movements dated on or before that date** — never a typed number.

- ``on_hand_as_of(item, as_at, locations=None)`` — one item at one location, several locations
  (a location and what is inside it) or every location; one aggregate over the index
  ``inventory_movement_asof_idx`` (organisation, item, location, date) INCLUDE (base_qty): an
  index-only scan, under 50 ms with a million movements (``tests/test_inventory_asof_perf.py``).
- ``on_hand_by_item_location(organisation, as_at, items=None, locations=None)`` — the on-hand
  pivot's figures: ``{(item_id, location_id): qty}`` for the pairs with movements, at a date.
- ``MovementLedgerProvider`` — the as-of provider of ``StockLevelService`` (H-03-T05): the lowest
  on hand from a date onwards, from the movement history. Installed by ``InventoryConfig.ready``.
  Stock changed without a movement (only possible by calling the level service directly, as the
  H-03 tests do) counts as having been there all along: the provider adds the difference between
  the locked level row and the sum of the movements, which is zero when every change is a
  movement (``tieout_stocklevels``, H-03-T13, reports any difference).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.db.models import Q, Sum

from .models import StockLevel, StockMovement
from .stock import CurrentLevelProvider, LowestOnHand

ZERO = Decimal(0)


def _ids(values: Iterable[Any] | None) -> list[int] | None:
    if values is None:
        return None
    return [int(getattr(v, "pk", v)) for v in values]


def on_hand_as_of(item: Any, as_at: dt.date, locations: Iterable[Any] | Any = None) -> Decimal:
    """On hand of ``item`` at the end of ``as_at``: one location, several, or all (``None``)."""
    rows = StockMovement._base_manager.filter(
        organisation_id=item.organisation_id, item_id=item.pk, date__lte=as_at
    )
    if locations is not None:
        if hasattr(locations, "pk"):
            rows = rows.filter(location_id=locations.pk)
        else:
            rows = rows.filter(location_id__in=_ids(locations) or [])
    total = rows.aggregate(qty=Sum("base_qty"))["qty"]
    return Decimal(total) if total is not None else ZERO


def on_hand_by_item_location(
    organisation: Any,
    as_at: dt.date,
    items: Iterable[Any] | None = None,
    locations: Iterable[Any] | None = None,
) -> dict[tuple[int, int], Decimal]:
    """``{(item_id, location_id): on hand}`` at the end of ``as_at`` (pairs with movements)."""
    rows = StockMovement._base_manager.filter(organisation_id=organisation.pk, date__lte=as_at)
    item_ids, location_ids = _ids(items), _ids(locations)
    if item_ids is not None:
        rows = rows.filter(item_id__in=item_ids)
    if location_ids is not None:
        rows = rows.filter(location_id__in=location_ids)
    return {
        (int(r["item_id"]), int(r["location_id"])): Decimal(r["qty"])
        for r in rows.values("item_id", "location_id").annotate(qty=Sum("base_qty")).order_by()
    }


class MovementLedgerProvider(CurrentLevelProvider):
    """The back-dated check from the movement ledger (module docstring). A subclass of the H-03
    fallback: with no movements it answers the same (the level's current on hand)."""

    def lowest_on_hand_from(self, level: StockLevel, as_of_date: dt.date) -> LowestOnHand:
        rows = StockMovement._base_manager.filter(
            organisation_id=level.organisation_id,
            item_id=level.item_id,
            location_id=level.location_id,
        )
        sums = rows.aggregate(
            total=Sum("base_qty"), upto=Sum("base_qty", filter=Q(date__lte=as_of_date))
        )
        total, upto = sums["total"] or ZERO, sums["upto"] or ZERO
        running = Decimal(level.qty_on_hand) - total + upto  # on hand at the end of as_of_date
        lowest = LowestOnHand(running, as_of_date)
        later = (
            rows.filter(date__gt=as_of_date)
            .values("date")
            .annotate(qty=Sum("base_qty"))
            .order_by("date")
        )
        for row in later:
            running += row["qty"]
            if running < lowest.qty:
                lowest = LowestOnHand(running, row["date"])
        return lowest
