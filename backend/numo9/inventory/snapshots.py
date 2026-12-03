"""Daily stock snapshots (H-10-T02): the closing on hand of every stocked item × location per day.

A snapshot row for ``(item, location, date)`` holds the **sum of the stock movements dated on or
before that date** — quantity (``base_qty``) and value (``total_cost``, revaluations included) —
so it equals the as-of on hand (``numo9.inventory.asof.on_hand_as_of``) and the valuation
report's figures for that date. Rows are sparse: a pair with nothing on hand and no value has no
row (absent = 0). The movement analysis (H-10-T03 …) reads them for stock-out days and the
average inventory value.

Building (``build`` — one SQL statement): the movements before the range give each pair's opening
figures; the movements inside it, summed per day, run forward with a window function over a
day × pair grid; non-zero days are inserted after the range's old rows are deleted. A build
never depends on earlier snapshot rows, so any range can be rebuilt on its own.

Coverage (``SnapshotState``): the snapshots are complete from ``first_date`` through
``last_date``. ``ensure(organisation, from, to)`` extends that range to cover a request (an
analysis window), rebuilds from ``dirty_from`` when a movement changed the past, and records the
build; everything runs in one transaction under the organisation's advisory lock.

Back-dated and late movements: ``MovementService.record`` / ``reverse`` call ``mark_changed`` in
the movement's own transaction — ``dirty_from`` moves to the movement's date when it is earlier
(one cheap conditional update; no lock is taken once ``dirty_from`` is already that early). The
nightly job (``nightly``, platform job ``numo9.inventory.stock_snapshots``) builds every
organisation through its local yesterday, always rebuilds the last ``NIGHTLY_REBUILD_DAYS`` days
(a safety net for a movement whose mark raced the very first build), compacts and keeps the
monthly partitions ready. History before the first build comes from the command
``manage.py backfill_stock_snapshots`` (``backfill``: month by month, newest first, one
transaction per month).

Retention (ADR-0005 layout, ``snapshot_partitions``): daily rows for ``DAILY_YEARS`` years
(from the first day of the month three years back), only **month-end** rows before that —
``compact`` deletes the others, and a build never writes them.
"""

from __future__ import annotations

import datetime as dt
import logging
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import connection, transaction
from django.db.models import Min, Q
from django.utils import timezone

from numo9.tenancy.context import org_context

from .analytics_models import SnapshotState, StockDailySnapshot
from .snapshot_partitions import (
    MONTHS_AHEAD,
    add_months,
    default_rows,
    ensure_months,
    month_start,
)

logger = logging.getLogger(__name__)

JOB = "numo9.inventory.stock_snapshots"
#: Daily rows are kept this many years; month-end rows only before that.
DAILY_YEARS = 3
#: Days the nightly job always rebuilds (safety net, module docstring).
NIGHTLY_REBUILD_DAYS = 7
#: Advisory lock class of an organisation's snapshot build ("SNAP").
LOCK_CLASS = 0x534E4150
ZERO = Decimal(0)
ONE_DAY = dt.timedelta(days=1)


def local_today(organisation: Any) -> dt.date:
    from numo9.contacts.models import organisation_today

    return organisation_today(organisation)


def retention_cutoff(today: dt.date) -> dt.date:
    """Daily rows are kept from this date (the first day of the month three years back)."""
    return add_months(month_start(today), -12 * DAILY_YEARS)


def is_month_end(day: dt.date) -> bool:
    return (day + ONE_DAY).day == 1


# ---- building -----------------------------------------------------------------------------------

_BUILD_SQL = """
WITH base AS (
  SELECT item_id, location_id, SUM(base_qty) AS qty, SUM(total_cost) AS value
  FROM inventory_stockmovement
  WHERE organisation_id = %(org)s AND date < %(start)s
  GROUP BY item_id, location_id
  HAVING SUM(base_qty) <> 0 OR SUM(total_cost) <> 0),
daily AS (
  SELECT item_id, location_id, date, SUM(base_qty) AS qty, SUM(total_cost) AS value
  FROM inventory_stockmovement
  WHERE organisation_id = %(org)s AND date BETWEEN %(start)s AND %(end)s
  GROUP BY item_id, location_id, date),
pairs AS (
  SELECT item_id, location_id FROM base UNION SELECT item_id, location_id FROM daily),
running AS (
  SELECT p.item_id, p.location_id, g.day::date AS day,
    COALESCE(b.qty, 0) + SUM(COALESCE(d.qty, 0)) OVER w AS qty,
    COALESCE(b.value, 0) + SUM(COALESCE(d.value, 0)) OVER w AS value
  FROM pairs p
  CROSS JOIN generate_series(%(start)s::date, %(end)s::date, interval '1 day') AS g(day)
  LEFT JOIN base b ON b.item_id = p.item_id AND b.location_id = p.location_id
  LEFT JOIN daily d
    ON d.item_id = p.item_id AND d.location_id = p.location_id AND d.date = g.day::date
  WINDOW w AS (PARTITION BY p.item_id, p.location_id ORDER BY g.day))
INSERT INTO inventory_stockdailysnapshot (organisation_id, date, item_id, location_id, qty, value)
SELECT %(org)s, day, item_id, location_id, qty, value FROM running
WHERE (qty <> 0 OR value <> 0)
  AND (day >= %(cutoff)s OR EXTRACT(DAY FROM day + 1) = 1)
"""


def _lock(cursor: Any, organisation: Any) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [LOCK_CLASS, int(organisation.pk)])


def _build(cursor: Any, organisation: Any, start: dt.date, end: dt.date, cutoff: dt.date) -> int:
    """Replace the organisation's rows from ``start`` through ``end`` (module docstring)."""
    ensure_months(cursor, start, end)
    cursor.execute(
        "DELETE FROM inventory_stockdailysnapshot "
        "WHERE organisation_id = %s AND date BETWEEN %s AND %s",
        [organisation.pk, start, end],
    )
    cursor.execute(
        _BUILD_SQL,
        {"org": organisation.pk, "start": start, "end": end, "cutoff": cutoff},
    )
    return max(int(cursor.rowcount), 0)


@dataclass
class EnsureResult:
    rows: int = 0
    ranges: list[tuple[dt.date, dt.date]] = field(default_factory=list)
    first_date: dt.date | None = None
    last_date: dt.date | None = None


def ensure(
    organisation: Any,
    date_from: dt.date,
    date_to: dt.date,
    *,
    rebuild: bool = False,
    today: dt.date | None = None,
) -> EnsureResult:
    """Snapshots complete from ``date_from`` through ``date_to`` (and the state's whole range
    clean of changes); ``rebuild`` also rewrites the requested range itself. One transaction."""
    if date_to < date_from:
        raise ValueError("the range ends before it starts")
    started = time.monotonic()
    cutoff = retention_cutoff(today or local_today(organisation))
    result = EnsureResult()
    with org_context(organisation), transaction.atomic(), connection.cursor() as cursor:
        _lock(cursor, organisation)
        state = (
            SnapshotState._base_manager.select_for_update()
            .filter(organisation_id=organisation.pk)
            .first()
        )
        ranges: list[tuple[dt.date, dt.date]] = []
        if state is None:
            ranges.append((date_from, date_to))
            first, last = date_from, date_to
        else:
            first, last = state.first_date, state.last_date
            if rebuild:
                ranges.append((date_from, date_to))
            if state.dirty_from is not None and state.dirty_from <= last:
                ranges.append((max(state.dirty_from, first), last))
            if date_from < first:
                ranges.append((date_from, first - ONE_DAY))
            if date_to > last:
                ranges.append((last + ONE_DAY, date_to))
            first, last = min(first, date_from), max(last, date_to)
        result.first_date, result.last_date = first, last
        if not ranges and state is not None and state.dirty_from is None:
            return result
        for start, end in _merge(ranges):
            result.rows += _build(cursor, organisation, start, end, cutoff)
            result.ranges.append((start, end))
        if state is None:
            state = SnapshotState(organisation=organisation)
        state.first_date, state.last_date, state.dirty_from = first, last, None
        state.built_at = timezone.now()
        state.rows = min(result.rows, 2**31 - 1)
        state.duration_ms = int((time.monotonic() - started) * 1000)
        state.save()
    return result


def _merge(ranges: list[tuple[dt.date, dt.date]]) -> list[tuple[dt.date, dt.date]]:
    """Overlapping or touching ranges joined, in date order."""
    merged: list[tuple[dt.date, dt.date]] = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1] + ONE_DAY:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def mark_changed(organisation_id: int, day: dt.date) -> None:
    """A stock movement dated ``day`` was recorded: the snapshots from ``day`` need a rebuild.
    Called inside the movement's transaction; updates (and locks) the state row only when
    ``dirty_from`` moves earlier."""
    SnapshotState._base_manager.filter(organisation_id=organisation_id).filter(
        Q(dirty_from__isnull=True) | Q(dirty_from__gt=day)
    ).update(dirty_from=day)


# ---- reading ------------------------------------------------------------------------------------


def on_hand(organisation: Any, item: Any, location: Any, day: dt.date) -> tuple[Decimal, Decimal]:
    """(quantity, value) of the snapshot of ``day`` — (0, 0) when the pair has no row."""
    with org_context(organisation):
        row = (
            StockDailySnapshot._base_manager.filter(
                organisation_id=organisation.pk,
                date=day,
                item_id=getattr(item, "pk", item),
                location_id=getattr(location, "pk", location),
            )
            .values_list("qty", "value")
            .first()
        )
    return (Decimal(row[0]), Decimal(row[1])) if row else (ZERO, ZERO)


def state_of(organisation: Any) -> dict[str, Any]:
    state = SnapshotState._base_manager.filter(organisation_id=organisation.pk).first()
    if state is None:
        return {"first_date": None, "last_date": None, "built_at": None}
    return {
        "first_date": state.first_date.isoformat(),
        "last_date": state.last_date.isoformat(),
        "built_at": state.built_at.isoformat(),
    }


# ---- history, retention, nightly ----------------------------------------------------------------


def first_movement_date(organisation: Any) -> dt.date | None:
    from .models import StockMovement

    with org_context(organisation):
        found = StockMovement._base_manager.filter(organisation_id=organisation.pk).aggregate(
            first=Min("date")
        )["first"]
    return found  # type: ignore[no-any-return]


def backfill(
    organisation: Any,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    *,
    today: dt.date | None = None,
) -> int:
    """Rebuild the history month by month, newest first (one transaction per month); rows
    written. Defaults: the first movement's date through the organisation's yesterday."""
    today = today or local_today(organisation)
    date_to = date_to or today - ONE_DAY
    date_from = date_from or first_movement_date(organisation)
    if date_from is None or date_to < date_from:
        return 0
    total = 0
    end = date_to
    while end >= date_from:
        start = max(month_start(end), date_from)
        total += ensure(organisation, start, end, rebuild=True, today=today).rows
        end = start - ONE_DAY
    return total


def compact(organisation: Any, today: dt.date | None = None) -> int:
    """Delete the daily rows older than the retention cutoff except month-ends; rows deleted."""
    cutoff = retention_cutoff(today or local_today(organisation))
    with org_context(organisation), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(
            "DELETE FROM inventory_stockdailysnapshot WHERE organisation_id = %s AND date < %s "
            "AND EXTRACT(DAY FROM date + 1) <> 1",
            [organisation.pk, cutoff],
        )
        return max(int(cursor.rowcount), 0)


def organisations_with_stock() -> list[Any]:
    from numo9.tenancy.models import Organisation

    from .models import StockMovement

    ids = set(
        StockMovement._base_manager.values_list("organisation_id", flat=True).distinct().order_by()
    )
    ids |= set(SnapshotState._base_manager.values_list("organisation_id", flat=True))
    return list(Organisation.objects.filter(pk__in=ids).order_by("pk"))


def maintain_partitions(today: dt.date | None = None) -> dict[str, Any]:
    """Current month through month + 3 exist; rows in the default partition are an alarm."""
    today = today or dt.date.today()
    with transaction.atomic(), connection.cursor() as cursor:
        created = ensure_months(cursor, month_start(today), add_months(today, MONTHS_AHEAD))
        stray = default_rows(cursor)
    if stray:
        logger.error("stock snapshot rows in the default partition: %s", stray)
    return {"created": created, "default_rows": stray}


def nightly(today: dt.date | None = None) -> dict[str, Any]:
    """Every organisation built through its local yesterday, the last days rebuilt, old daily
    rows compacted; a failing organisation is logged and skipped."""
    totals: dict[str, Any] = {"organisations": 0, "rows": 0, "compacted": 0, "failed": 0}
    totals.update(maintain_partitions(today))
    for organisation in organisations_with_stock():
        day = today or local_today(organisation)
        yesterday = day - ONE_DAY
        try:
            done = ensure(
                organisation,
                yesterday - dt.timedelta(days=NIGHTLY_REBUILD_DAYS - 1),
                yesterday,
                rebuild=True,
                today=day,
            )
            totals["compacted"] += compact(organisation, day)
        except Exception:  # one organisation's failure never stops the others
            logger.exception("stock snapshots failed", extra={"org_id": organisation.pk})
            totals["failed"] += 1
            continue
        totals["organisations"] += 1
        totals["rows"] += done.rows
    return totals
