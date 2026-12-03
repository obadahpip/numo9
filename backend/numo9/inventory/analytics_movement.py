"""Stock-movement analysis (H-10; definitions: ``docs/analytics/metrics.md``): how fast each item
sells at each location, how long its stock lasts and what is slow or dead.

One row per **item × location** of tracked stock that had stock on hand on some day of the window
(a daily snapshot row, H-10-T02) or sales in it. The window is ``window`` days (30 / 90 / 180 /
365) ending on ``as_at``, both included.

**Velocity & σ** (H-10-T03) — from the ``SalesItemFact`` snapshot (H-09): the net quantity sold
per day (invoice lines of current revisions, voids negated, credit notes negative — so net of
returns). A credit-note row without a location (goods not back in stock) counts at the
organisation's default location. Per pair:

- **history start** = the first stock movement or sale of the pair; when it falls inside the
  window, the pair has **insufficient history** and only the days from it count (``days``);
- **stock-out days** = days (from the history start) whose closing on hand (snapshot) is 0 or less
  and with no sale — with ``exclude_stockouts`` they leave the day count;
- **velocity** = Σ net quantity ÷ counted days (4 dp, half-up); 0 with no counted days;
- **σ** = sample standard deviation of the daily net quantity over the counted days (days without
  a sale count as 0; ``STDEV.S``), 4 dp; 0 with fewer than two days.

The snapshots of the window are made complete first (``snapshots.ensure``), so the figures read
the same movements the stock card shows.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import connection, transaction

from numo9.tenancy.context import org_context

from . import snapshots

WINDOWS = (30, 90, 180, 365)
DEFAULT_WINDOW = 90
TRACKED = "tracked"
ZERO = Decimal(0)
Q4 = Decimal("0.0001")


class MovementError(ValueError):
    """A query the service refuses (``field`` names the parameter)."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class MovementQuery:
    as_at: dt.date
    window: int = DEFAULT_WINDOW
    exclude_stockouts: bool = False
    location_id: int | None = None

    def __post_init__(self) -> None:
        if self.window not in WINDOWS:
            raise MovementError("window", f"window must be one of {WINDOWS}")

    @property
    def start(self) -> dt.date:
        return self.as_at - dt.timedelta(days=self.window - 1)


def q4(value: Decimal) -> Decimal:
    return value.quantize(Q4, rounding=ROUND_HALF_UP)


@dataclass
class PairVelocity:
    item_id: int
    location_id: int
    first_date: dt.date | None
    history_days: int  # days of the window from the history start
    stockout_days: int
    sold: Decimal  # net quantity sold in those days
    sum_squares: Decimal
    exclude_stockouts: bool = False
    window: int = DEFAULT_WINDOW
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def insufficient_history(self) -> bool:
        return self.history_days < self.window

    @property
    def days(self) -> int:
        """The days the velocity divides by."""
        if self.exclude_stockouts:
            return max(self.history_days - self.stockout_days, 0)
        return self.history_days

    @property
    def velocity(self) -> Decimal:
        return q4(self.sold / self.days) if self.days > 0 else q4(ZERO)

    @property
    def sigma(self) -> Decimal:
        n = self.days
        if n < 2:
            return q4(ZERO)
        variance = (self.sum_squares - self.sold * self.sold / n) / (n - 1)
        return q4(max(variance, ZERO).sqrt())


_VELOCITY_SQL = """
WITH sales AS (
  SELECT f.item_id, COALESCE(f.location_id, %(default)s) AS location_id, f.date,
         SUM(f.qty_base) AS qty
  FROM inventory_salesitemfact f JOIN items_item i ON i.id = f.item_id
  WHERE f.organisation_id = %(org)s AND f.date BETWEEN %(start)s AND %(end)s
    AND i.type = 'tracked'
  GROUP BY 1, 2, 3),
stock AS (
  SELECT item_id, location_id, date, qty FROM inventory_stockdailysnapshot
  WHERE organisation_id = %(org)s AND date BETWEEN %(start)s AND %(end)s),
pairs AS (
  SELECT DISTINCT item_id, location_id FROM stock
  UNION SELECT DISTINCT item_id, location_id FROM sales),
firsts AS (
  SELECT m.item_id, m.location_id, MIN(m.date) AS first
  FROM inventory_stockmovement m JOIN pairs p
    ON p.item_id = m.item_id AND p.location_id = m.location_id
  WHERE m.organisation_id = %(org)s AND m.date <= %(end)s
  GROUP BY 1, 2),
first_sales AS (SELECT item_id, location_id, MIN(date) AS first FROM sales GROUP BY 1, 2),
spans AS (
  SELECT p.item_id, p.location_id,
         LEAST(f.first, fs.first) AS first,
         GREATEST(%(start)s::date, COALESCE(LEAST(f.first, fs.first), %(start)s::date)) AS since
  FROM pairs p
  LEFT JOIN firsts f ON f.item_id = p.item_id AND f.location_id = p.location_id
  LEFT JOIN first_sales fs ON fs.item_id = p.item_id AND fs.location_id = p.location_id),
sold AS (
  SELECT s.item_id, s.location_id, SUM(s.qty) AS qty, SUM(s.qty * s.qty) AS squares,
         COUNT(*) FILTER (WHERE s.qty <> 0 AND COALESCE(k.qty, 0) <= 0) AS sale_days_out
  FROM sales s LEFT JOIN stock k
    ON k.item_id = s.item_id AND k.location_id = s.location_id AND k.date = s.date
  GROUP BY 1, 2),
held AS (
  SELECT k.item_id, k.location_id, COUNT(*) AS days
  FROM stock k JOIN spans sp ON sp.item_id = k.item_id AND sp.location_id = k.location_id
  WHERE k.qty > 0 AND k.date >= sp.since
  GROUP BY 1, 2)
SELECT sp.item_id, sp.location_id, sp.first, (%(end)s::date - sp.since + 1) AS history_days,
       COALESCE(h.days, 0), COALESCE(s.sale_days_out, 0), COALESCE(s.qty, 0),
       COALESCE(s.squares, 0)
FROM spans sp
LEFT JOIN sold s ON s.item_id = sp.item_id AND s.location_id = sp.location_id
LEFT JOIN held h ON h.item_id = sp.item_id AND h.location_id = sp.location_id
WHERE %(location)s::bigint IS NULL OR sp.location_id = %(location)s::bigint
"""


def prepare(organisation: Any, query: MovementQuery) -> None:
    """The snapshots of the window (and the day before it: the opening stock) are complete."""
    snapshots.ensure(organisation, query.start - dt.timedelta(days=1), query.as_at)


def run_sql(organisation: Any, sql: str, params: dict[str, Any]) -> list[tuple[Any, ...]]:
    with org_context(organisation), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SET LOCAL jit = off")  # short aggregates (H-09-T12)
        cursor.execute(sql, params)
        return [tuple(row) for row in cursor.fetchall()]


def base_params(organisation: Any, query: MovementQuery) -> dict[str, Any]:
    from .locations import default_location

    return {
        "org": organisation.pk,
        "start": query.start,
        "end": query.as_at,
        "default": default_location(organisation).pk,
        "location": query.location_id,
    }


def velocities(
    organisation: Any, query: MovementQuery, *, ensure: bool = True
) -> dict[tuple[int, int], PairVelocity]:
    """Velocity and σ of every item × location of the window (module docstring)."""
    if ensure:
        prepare(organisation, query)
    out: dict[tuple[int, int], PairVelocity] = {}
    for (
        item_id, location_id, first, history_days, held, sale_days_out, sold, squares,
    ) in run_sql(organisation, _VELOCITY_SQL, base_params(organisation, query)):  # fmt: skip
        history_days = int(history_days)
        out[(item_id, location_id)] = PairVelocity(
            item_id=item_id,
            location_id=location_id,
            first_date=first,
            history_days=history_days,
            stockout_days=max(history_days - int(held) - int(sale_days_out), 0),
            sold=Decimal(sold),
            sum_squares=Decimal(squares),
            exclude_stockouts=query.exclude_stockouts,
            window=query.window,
        )
    return out
