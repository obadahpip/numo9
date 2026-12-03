"""Stock-movement analysis (H-10; definitions: ``docs/analytics/metrics.md``): how fast each item
sells at each location, how long its stock lasts and what is slow or dead.

One row per **item × location** of tracked stock that had stock on hand on some day of the window
(a daily snapshot row, H-10-T02) or sales in it. The window is ``window`` days (30 / 90 / 180 /
365) ending on ``as_at``, both included.

**Velocity & σ** (H-10-T03) — from the ``SalesItemFact`` snapshot (H-09): the net quantity sold
per day (invoice lines of current revisions, voids negated, credit notes negative — so net of
returns). A credit-note row without a location (goods not back in stock) counts at the
organisation's default location (left out when the organisation has none). Per pair:

- **history start** = the first stock movement or sale of the pair; when it falls inside the
  window, the pair has **insufficient history** and only the days from it count (``days``);
- **stock-out days** = days (from the history start) whose closing on hand (snapshot) is 0 or less
  and with no sale — with ``exclude_stockouts`` they leave the day count;
- **velocity** = Σ net quantity ÷ counted days (4 dp, half-up); 0 with no counted days;
- **σ** = sample standard deviation of the daily net quantity over the counted days (days without
  a sale count as 0; ``STDEV.S``), 4 dp; 0 with fewer than two days.

**Cover, sell-through, turnover, DIO** (H-10-T04) — per pair, over the same days:

- **on hand** = the closing snapshot of ``as_at`` (quantity and value; negative = back-order);
- **days of cover** = on hand ÷ velocity = on hand × days ÷ Σ net quantity (1 dp) — 0 when
  nothing is on hand (or a back-order), none ("No recent sales") when the net quantity sold is 0
  or less while stock is on hand;
- **last sale** = the latest date with an invoice row of the pair (any time up to ``as_at``);
  **last receipt** = the latest receipt, assembly receipt or transfer in with a positive quantity;
- **sell-through %** = Σ net quantity ÷ (opening on hand — the closing snapshot of the day before
  the window — + received in the window: receipts, assembly receipts and transfers in, net of
  their reversals) × 100, 1 dp; none when that stock is 0 or less;
- **average inventory value** = Σ daily snapshot values ÷ days (from the history start; a day
  without a row is 0); **COGS** = Σ ``cogs_base`` of the pair's facts in the window (cost
  corrections included);
- **turnover** = COGS ÷ average inventory value (2 dp, over the window — not annualised), none when
  the average value is 0 or less; **DIO** = average inventory value ÷ COGS × days (1 dp), none when
  COGS is 0 or less.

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
  SELECT f.item_id, COALESCE(f.location_id, %(default)s::bigint) AS location_id, f.date,
         SUM(f.qty_base) AS qty
  FROM inventory_salesitemfact f JOIN items_item i ON i.id = f.item_id
  WHERE f.organisation_id = %(org)s AND f.date BETWEEN %(start)s AND %(end)s
    AND i.type = 'tracked' AND COALESCE(f.location_id, %(default)s::bigint) IS NOT NULL
  GROUP BY 1, 2, 3),
held AS (
  -- One pass over the window's snapshots: days with stock. A snapshot row never predates the
  -- pair's first movement, so every row is inside the pair's history.
  SELECT item_id, location_id, COUNT(*) FILTER (WHERE qty > 0) AS days
  FROM inventory_stockdailysnapshot
  WHERE organisation_id = %(org)s AND date BETWEEN %(start)s AND %(end)s
  GROUP BY 1, 2),
sold AS (
  -- The closing stock of each sale day through the primary key (one lookup per sale day).
  SELECT s.item_id, s.location_id, SUM(s.qty) AS qty, SUM(s.qty * s.qty) AS squares,
         MIN(s.date) AS first,
         COUNT(*) FILTER (WHERE s.qty <> 0 AND COALESCE(k.qty, 0) <= 0) AS sale_days_out
  FROM sales s LEFT JOIN inventory_stockdailysnapshot k
    ON k.organisation_id = %(org)s AND k.date = s.date AND k.item_id = s.item_id
   AND k.location_id = s.location_id
  GROUP BY 1, 2),
pairs AS (
  SELECT item_id, location_id FROM held UNION SELECT item_id, location_id FROM sold),
firsts AS (
  SELECT m.item_id, m.location_id, MIN(m.date) AS first
  FROM inventory_stockmovement m JOIN pairs p
    ON p.item_id = m.item_id AND p.location_id = m.location_id
  WHERE m.organisation_id = %(org)s AND m.date <= %(end)s
  GROUP BY 1, 2),
spans AS (
  SELECT p.item_id, p.location_id, LEAST(f.first, s.first) AS first,
         GREATEST(%(start)s::date, COALESCE(LEAST(f.first, s.first), %(start)s::date)) AS since,
         s.qty, s.squares, s.sale_days_out, h.days AS held
  FROM pairs p
  LEFT JOIN firsts f ON f.item_id = p.item_id AND f.location_id = p.location_id
  LEFT JOIN sold s ON s.item_id = p.item_id AND s.location_id = p.location_id
  LEFT JOIN held h ON h.item_id = p.item_id AND h.location_id = p.location_id)
SELECT item_id, location_id, first, (%(end)s::date - since + 1) AS history_days,
       COALESCE(held, 0), COALESCE(sale_days_out, 0), COALESCE(qty, 0), COALESCE(squares, 0)
FROM spans
WHERE %(location)s::bigint IS NULL OR location_id = %(location)s::bigint
"""


def prepare(organisation: Any, query: MovementQuery) -> None:
    """The snapshots of the window (and the day before it: the opening stock) are complete."""
    snapshots.ensure(organisation, query.start - dt.timedelta(days=1), query.as_at)


def run_sql(organisation: Any, sql: str, params: dict[str, Any]) -> list[tuple[Any, ...]]:
    with org_context(organisation), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SET LOCAL jit = off")  # short aggregates (H-09-T12)
        cursor.execute(sql, params)
        return [tuple(row) for row in cursor.fetchall()]


def default_location_id(organisation: Any) -> int | None:
    """The default location (credit-note rows without a location count there); None when the
    organisation has none — those rows are then left out (never an error on a read)."""
    from .models import Location

    found = (
        Location._base_manager.filter(
            organisation_id=organisation.pk, is_default=True, deleted_at__isnull=True
        )
        .values_list("pk", flat=True)
        .first()
    )
    return int(found) if found is not None else None


def base_params(organisation: Any, query: MovementQuery) -> dict[str, Any]:
    return {
        "org": organisation.pk,
        "start": query.start,
        "end": query.as_at,
        "default": default_location_id(organisation),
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


# ---- cover, sell-through, turnover, DIO (H-10-T04) ----------------------------------------------

Q1 = Decimal("0.1")
Q2 = Decimal("0.01")
HUNDRED = Decimal(100)
RECEIPT_TYPES = ("receipt", "assembly_receipt", "transfer_in")


def q(value: Decimal, places: Decimal) -> Decimal:
    return value.quantize(places, rounding=ROUND_HALF_UP)


@dataclass
class MovementRow:
    """Every figure of one item × location (module docstring)."""

    item_id: int
    location_id: int
    velocity: PairVelocity
    on_hand: Decimal = ZERO
    on_hand_value: Decimal = ZERO
    opening: Decimal = ZERO
    received: Decimal = ZERO
    cogs: Decimal = ZERO
    value_days: Decimal = ZERO  # Σ daily snapshot values
    last_sale: dt.date | None = None
    last_receipt: dt.date | None = None
    cls: str = ""  # Fast / Normal / Slow / Dead (H-10-T05, analytics_classes)
    reason: str = ""

    @property
    def sold(self) -> Decimal:
        return self.velocity.sold

    @property
    def days(self) -> int:
        return self.velocity.days

    @property
    def back_order(self) -> bool:
        return self.on_hand < 0

    @property
    def cover_days(self) -> Decimal | None:
        """None = no recent sales while stock is on hand (cover ∞)."""
        if self.on_hand <= 0:
            return q(ZERO, Q1)
        if self.sold <= 0 or self.days <= 0:
            return None
        return q(self.on_hand * self.days / self.sold, Q1)

    @property
    def sell_through(self) -> Decimal | None:
        available = self.opening + self.received
        if available <= 0:
            return None
        return q(self.sold * HUNDRED / available, Q1)

    @property
    def average_value(self) -> Decimal:
        history = self.velocity.history_days
        return q(self.value_days / history, Q2) if history > 0 else q(ZERO, Q2)

    @property
    def turnover(self) -> Decimal | None:
        history = self.velocity.history_days
        if history <= 0 or self.value_days <= 0:
            return None
        return q(self.cogs * history / self.value_days, Q2)

    @property
    def dio(self) -> Decimal | None:
        history = self.velocity.history_days
        if self.cogs <= 0 or history <= 0:
            return None
        return q(self.value_days / self.cogs, Q1)  # (Σ value ÷ days) ÷ COGS × days


_SNAPSHOT_SQL = (
    "SELECT item_id, location_id,"
    " SUM(qty) FILTER (WHERE date = %(end)s), SUM(value) FILTER (WHERE date = %(end)s),"
    " SUM(qty) FILTER (WHERE date = %(before)s),"
    " SUM(value) FILTER (WHERE date BETWEEN %(start)s AND %(end)s)"
    " FROM inventory_stockdailysnapshot"
    " WHERE organisation_id = %(org)s AND date BETWEEN %(before)s AND %(end)s"
    " AND (%(location)s::bigint IS NULL OR location_id = %(location)s::bigint)"
    " GROUP BY 1, 2"
)

_RECEIPTS_SQL = (
    "SELECT item_id, location_id,"
    " SUM(base_qty) FILTER (WHERE date BETWEEN %(start)s AND %(end)s),"
    " MAX(date) FILTER (WHERE base_qty > 0)"
    " FROM inventory_stockmovement"
    " WHERE organisation_id = %(org)s AND date <= %(end)s AND type = ANY(%(types)s)"
    " AND (%(location)s::bigint IS NULL OR location_id = %(location)s::bigint)"
    " GROUP BY 1, 2"
)

_SALES_SQL = (
    "SELECT f.item_id, COALESCE(f.location_id, %(default)s::bigint) AS location_id,"
    " SUM(f.cogs_base) FILTER (WHERE f.date BETWEEN %(start)s AND %(end)s),"
    " MAX(f.date) FILTER (WHERE f.kind = 'invoice' AND f.qty_base > 0)"
    " FROM inventory_salesitemfact f JOIN items_item i ON i.id = f.item_id"
    " WHERE f.organisation_id = %(org)s AND f.date <= %(end)s AND i.type = 'tracked'"
    " AND COALESCE(f.location_id, %(default)s::bigint) IS NOT NULL"
    " AND (%(location)s::bigint IS NULL"
    "  OR COALESCE(f.location_id, %(default)s::bigint) = %(location)s::bigint)"
    " GROUP BY 1, 2"
)


def analyse(organisation: Any, query: MovementQuery, *, ensure: bool = True) -> list[MovementRow]:
    """Velocity, σ, cover, sell-through, turnover and DIO of every pair of the window."""
    pairs = velocities(organisation, query, ensure=ensure)
    params = {
        **base_params(organisation, query),
        "before": query.start - dt.timedelta(days=1),
        "types": list(RECEIPT_TYPES),
    }
    rows = {key: MovementRow(key[0], key[1], velocity) for key, velocity in pairs.items()}
    for item_id, location_id, qty, value, opening, value_days in run_sql(
        organisation, _SNAPSHOT_SQL, params
    ):
        row = rows.get((item_id, location_id))
        if row is not None:
            row.on_hand, row.on_hand_value = Decimal(qty or 0), Decimal(value or 0)
            row.opening, row.value_days = Decimal(opening or 0), Decimal(value_days or 0)
    for item_id, location_id, received, last in run_sql(organisation, _RECEIPTS_SQL, params):
        row = rows.get((item_id, location_id))
        if row is not None:
            row.received, row.last_receipt = Decimal(received or 0), last
    for item_id, location_id, cogs, last in run_sql(organisation, _SALES_SQL, params):
        row = rows.get((item_id, location_id))
        if row is not None:
            row.cogs, row.last_sale = Decimal(cogs or 0), last
    return sorted(rows.values(), key=lambda r: (r.item_id, r.location_id))
