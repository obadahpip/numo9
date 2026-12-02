"""Best-selling SKU rankings (H-09-T06; definitions: ``docs/analytics/metrics.md``).

``rankings(organisation, query)`` ranks the items sold in a period from the ``SalesItemFact``
snapshot, in **one SQL statement** with window functions:

1. ``cur`` / ``prev`` — Σ quantity, revenue and COGS per item over the period and over the
   **comparison period** (the same number of days just before), with the filters: category (and
   its sub-categories), location, customer, price list, item type;
2. ``ROW_NUMBER() OVER (ORDER BY <metric> DESC, item code)`` ranks each period — the metric is
   quantity, revenue, margin $ (revenue − COGS) or margin % (margin ÷ revenue × 100);
3. the two are joined: **rank movement** = previous rank − rank (positive = up; none = new);
4. ``SUM(revenue) OVER (ORDER BY revenue DESC, code ROWS UNBOUNDED PRECEDING)`` gives each item's
   cumulative revenue — what the ABC classes read (H-09-T07) — and ``SUM() OVER ()`` the totals.

Margin rankings count only items that carry a cost — tracked stock; services and untracked goods
have margin **n/a** (``margin`` / ``margin_pct`` None) and are left out of them, as are items
without revenue for margin %. Every row reached by a ranking is returned in rank order
(``RankingResult.rows``); ``top`` / ``bottom`` slice it for the screen and the widget.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import connection, transaction

from numo9.tenancy.context import org_context

ZERO = Decimal("0.00")
METRICS = ("qty", "revenue", "margin", "margin_pct")
ITEM_TYPES = ("tracked", "untracked", "service")
MARGIN_METRICS = frozenset({"margin", "margin_pct"})
COSTED_TYPE = "tracked"


class RankingError(ValueError):
    """A query the service refuses (``field`` names the parameter)."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class RankingQuery:
    date_from: dt.date
    date_to: dt.date
    metric: str = "revenue"
    category_id: int | None = None
    location_id: int | None = None
    customer_id: int | None = None
    price_list_id: int | None = None
    item_type: str | None = None

    def __post_init__(self) -> None:
        if self.metric not in METRICS:
            raise RankingError("metric", f"metric must be one of {', '.join(METRICS)}")
        if self.date_to < self.date_from:
            raise RankingError("date_to", "the period ends before it starts")
        if self.item_type is not None and self.item_type not in ITEM_TYPES:
            raise RankingError("item_type", f"item type must be one of {', '.join(ITEM_TYPES)}")

    @property
    def previous(self) -> tuple[dt.date, dt.date]:
        """The comparison period: as many days, just before."""
        days = (self.date_to - self.date_from).days
        end = self.date_from - dt.timedelta(days=1)
        return end - dt.timedelta(days=days), end


@dataclass(frozen=True)
class RankRow:
    item_id: int
    code: str
    name: str
    item_type: str
    rank: int
    previous_rank: int | None
    qty: Decimal
    revenue: Decimal
    cogs: Decimal | None  # None: the item carries no cost (margin n/a)
    margin: Decimal | None
    margin_pct: Decimal | None
    previous_value: Decimal | None
    #: Cumulative revenue of the items ranked above by revenue, this one included (ABC).
    cumulative_revenue: Decimal
    abc: str = ""

    @property
    def movement(self) -> int | None:
        """Previous rank − rank (positive = moved up); None = new in the ranking."""
        return None if self.previous_rank is None else self.previous_rank - self.rank

    def value(self, metric: str) -> Decimal | None:
        return {
            "qty": self.qty,
            "revenue": self.revenue,
            "margin": self.margin,
            "margin_pct": self.margin_pct,
        }[metric]


@dataclass
class RankingResult:
    query: RankingQuery
    rows: list[RankRow]
    totals: dict[str, Decimal | int] = field(default_factory=dict)

    def top(self, n: int) -> list[RankRow]:
        return self.rows[:n]

    def bottom(self, n: int) -> list[RankRow]:
        return list(reversed(self.rows[-n:])) if n else []


# ---- SQL -----------------------------------------------------------------------------------------

_METRIC_SQL = {
    "qty": "qty",
    "revenue": "revenue",
    "margin": "revenue - cogs",
    "margin_pct": "(revenue - cogs) * 100 / NULLIF(revenue, 0)",
}


def _filters(query: RankingQuery, params: list[Any]) -> str:
    sql = ""
    if query.category_id is not None:
        sql += (
            " AND f.category_id IN (SELECT c.id FROM items_itemcategory c, items_itemcategory root"
            " WHERE root.id = %s AND c.organisation_id = root.organisation_id"
            " AND c.path LIKE root.path || '%%')"
        )
        params.append(query.category_id)
    for column, value in (
        ("f.location_id", query.location_id),
        ("f.customer_id", query.customer_id),
        ("f.price_list_id", query.price_list_id),
        ("i.type", query.item_type),
    ):
        if value is not None:
            sql += f" AND {column} = %s"
            params.append(value)
    return sql


def _totals_cte(
    name: str,
    organisation_id: int,
    dates: tuple[dt.date, dt.date],
    query: RankingQuery,
    params: list[Any],
) -> str:
    params.extend([organisation_id, dates[0], dates[1]])
    where = _filters(query, params)
    return (
        f"{name} AS ("  # noqa: S608 — fixed fragments; every value is a parameter
        "SELECT t.item_id, i.code, i.name, i.type, t.qty, t.revenue, t.cogs FROM ("
        " SELECT f.item_id, SUM(f.qty_base) AS qty, SUM(f.revenue_base) AS revenue,"
        "  SUM(f.cogs_base) AS cogs"
        " FROM inventory_salesitemfact f JOIN items_item i ON i.id = f.item_id"
        " WHERE f.organisation_id = %s AND f.date BETWEEN %s AND %s" + where +
        " GROUP BY f.item_id) t JOIN items_item i ON i.id = t.item_id)"
    )  # fmt: skip


def _eligible(metric: str) -> str:
    if metric == "margin":
        return f"type = '{COSTED_TYPE}'"
    if metric == "margin_pct":
        return f"type = '{COSTED_TYPE}' AND revenue <> 0"
    return "TRUE"


def _sql(organisation_id: int, query: RankingQuery) -> tuple[str, list[Any]]:
    params: list[Any] = []
    value = _METRIC_SQL[query.metric]
    eligible = _eligible(query.metric)
    cur = _totals_cte("cur", organisation_id, (query.date_from, query.date_to), query, params)
    prev = _totals_cte("prev", organisation_id, query.previous, query, params)
    sql = (
        f"WITH {cur}, {prev},"  # noqa: S608 — fixed fragments; every value is a parameter
        " ranked AS ("
        f"  SELECT cur.*, {value} AS value,"
        f"   ROW_NUMBER() OVER (ORDER BY {value} DESC, code, item_id) AS rank"
        f"  FROM cur WHERE {eligible}),"
        " prev_ranked AS ("
        f"  SELECT item_id, {value} AS value,"
        f"   ROW_NUMBER() OVER (ORDER BY {value} DESC, code, item_id) AS rank"
        f"  FROM prev WHERE {eligible}),"
        " shares AS ("
        "  SELECT item_id, SUM(revenue) OVER ("
        "   ORDER BY revenue DESC, code, item_id ROWS UNBOUNDED PRECEDING) AS cumulative"
        "  FROM cur)"
        " SELECT r.item_id, r.code, r.name, r.type, r.rank, p.rank, r.qty, r.revenue, r.cogs,"
        "  p.value, s.cumulative,"
        "  COUNT(*) OVER (), SUM(r.qty) OVER (), SUM(r.revenue) OVER (), SUM(r.cogs) OVER ()"
        " FROM ranked r LEFT JOIN prev_ranked p ON p.item_id = r.item_id"
        " JOIN shares s ON s.item_id = r.item_id"
        " ORDER BY r.rank"
    )
    return sql, params


def _money(value: Any) -> Decimal:
    return Decimal(value if value is not None else 0).quantize(Decimal("0.01"))


def _pct(margin: Decimal, revenue: Decimal) -> Decimal | None:
    if revenue == 0:
        return None
    return (margin * 100 / revenue).quantize(Decimal("0.1"))


def rankings(organisation: Any, query: RankingQuery) -> RankingResult:
    """Rank the organisation's items for ``query`` (module docstring)."""
    sql, params = _sql(organisation.pk, query)
    with org_context(organisation), transaction.atomic(), connection.cursor() as cursor:
        # A short, index-only aggregate: JIT compilation costs more than it saves (≈ 1 s of a
        # 1.2 s run on the 100,000-line fixture, H-09-T12).
        cursor.execute("SET LOCAL jit = off")
        cursor.execute(sql, params)
        fetched = cursor.fetchall()
    rows: list[RankRow] = []
    totals: dict[str, Decimal | int] = {
        "items": 0,
        "qty": Decimal(0),
        "revenue": ZERO,
        "cogs": ZERO,
    }
    for (
        item_id, code, name, kind, rank, previous_rank, qty, revenue, cogs, previous,
        cumulative, count, total_qty, total_revenue, total_cogs,
    ) in fetched:  # fmt: skip
        revenue, cogs = _money(revenue), _money(cogs)
        costed = kind == COSTED_TYPE
        margin = revenue - cogs if costed else None
        rows.append(
            RankRow(
                item_id=item_id,
                code=code,
                name=name,
                item_type=kind,
                rank=int(rank),
                previous_rank=int(previous_rank) if previous_rank is not None else None,
                qty=Decimal(qty),
                revenue=revenue,
                cogs=cogs if costed else None,
                margin=margin,
                margin_pct=_pct(margin, revenue) if margin is not None else None,
                previous_value=Decimal(previous) if previous is not None else None,
                cumulative_revenue=_money(cumulative),
            )
        )
        totals = {
            "items": int(count),
            "qty": Decimal(total_qty),
            "revenue": _money(total_revenue),
            "cogs": _money(total_cogs),
        }
    return RankingResult(query, rows, totals)
