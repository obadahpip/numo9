"""Helpers for the batch / serial tests (H-06): books with a batch-tracked item (PT-500 wood
stain) and a serial-tracked item (SAW-9 mitre saw), and movements through the real
MovementService with their tracking."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.inventory.models import (
    Batch,
    BatchLevel,
    MovementType,
    SerialNumber,
    StockMovement,
)
from numo9.inventory.movements import MovementLine, MovementService, Recorded
from numo9.inventory.tracking import BatchPick, Tracking
from numo9.items.models import Item, TrackingMode
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books
from tests.inventory_helpers import tracked_item

D = Decimal
DAY = dt.date(2026, 11, 20)


def tracking_books(name: str = "Maple & Pine Supply Co.") -> dict[str, Any]:
    books = stock_books(name)
    org = books["org"]
    books["stain"] = with_mode(tracked_item(org, "PT-500", name="Wood stain 500 mL"), "batch")
    books["saw"] = with_mode(tracked_item(org, "SAW-9", name="Mitre saw"), "serial")
    return books


def with_mode(item: Item, mode: str) -> Item:
    with org_context(item.organisation):
        item.tracking_mode = TrackingMode(mode)
        item.save()
        found: Item = Item.objects.get(pk=item.pk)
        return found


def batches(*picks: tuple[str, str] | tuple[str, str, str | None, str | None]) -> Tracking:
    """``("L-1", "5")`` or ``("L-1", "5", "2026-06-20", "2026-12-20")`` (mfg, expiry)."""
    made = []
    for pick in picks:
        number, qty, *dates = pick
        mfg = dt.date.fromisoformat(dates[0]) if dates and dates[0] else None
        expiry = dt.date.fromisoformat(dates[1]) if len(dates) > 1 and dates[1] else None
        made.append(BatchPick(number, D(qty), mfg, expiry))
    return Tracking(batches=tuple(made))


def serials(*numbers: str) -> Tracking:
    return Tracking(serials=tuple(numbers))


def record(
    books: dict[str, Any],
    item: str,
    qty: str,
    tracking: Tracking | None = None,
    *,
    kind: str | None = None,
    where: str = "main",
    day: dt.date = DAY,
    source_type: str = "tests.source",
    source_line_id: str = "",
    cost: str | None = "10.00",
) -> Recorded:
    """One movement of ``books[item]``: a receipt (at ``cost``) for a positive quantity, an
    issue for a negative one, unless ``kind`` says otherwise."""
    value = D(qty)
    kind = kind or (MovementType.RECEIPT if value > 0 else MovementType.ISSUE)
    contra = books["grni"] if value > 0 else books["cogs"]
    with org_context(books["org"]):
        return MovementService.record(
            [
                MovementLine(
                    books[item],
                    books[where],
                    value,
                    kind,
                    unit_cost=D(cost) if cost is not None and value > 0 else None,
                    contra_account=contra,
                    source_line_id=source_line_id,
                    tracking=tracking,
                )
            ],
            date=day,
            source_type=source_type,
            source_id="S",
            user=books["owner"],
        )


def transfer(
    books: dict[str, Any],
    item: str,
    qty: str,
    tracking: Tracking | None,
    src: str = "main",
    dst: str = "store",
    day: dt.date = DAY,
) -> list[StockMovement]:
    with org_context(books["org"]):
        return MovementService.record(
            [
                MovementLine(
                    books[item],
                    books[src],
                    -D(qty),
                    MovementType.TRANSFER_OUT,
                    source_line_id="L1",
                    tracking=tracking,
                ),
                MovementLine(
                    books[item], books[dst], D(qty), MovementType.TRANSFER_IN, source_line_id="L1"
                ),
            ],
            date=day,
            source_type="tests.transfer",
            source_id="T",
            user=books["owner"],
        ).movements


def serial(books: dict[str, Any], number: str, item: str = "saw") -> SerialNumber:
    with org_context(books["org"]):
        found: SerialNumber = SerialNumber.objects.select_related("location").get(
            item=books[item], number=number
        )
        return found


def level(books: dict[str, Any], number: str, where: str = "main", item: str = "stain") -> Decimal:
    with org_context(books["org"]):
        found = BatchLevel.objects.filter(
            batch__item=books[item], batch__number=number, location=books[where]
        ).first()
        return D(found.qty) if found is not None else D(0)


def batch(books: dict[str, Any], number: str, item: str = "stain") -> Batch:
    with org_context(books["org"]):
        found: Batch = Batch.objects.get(item=books[item], number=number)
        return found
