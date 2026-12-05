"""The KPI data-source catalogue (H-13-T03): the **only** figures a KPI formula may read.

A KPI's formula (Formula Registry, ADR-0014) has inputs (``R``, ``C``, ``AI`` …); each input is
bound to a data source of this catalogue by its code (``revenue``, ``cogs`` …). There is no free
SQL: a client KPI that needs a figure not listed here gets a **new catalogue entry** (a resolver
with its own tests), registered with ``register_source``.

A source is a ``KpiDataSource``: ``code``, ``label``, ``description``, ``unit`` (``CAD``,
``units``, ``days``, ``item-days``), the ``resolver`` (``SourceContext`` → ``SourceValue``) and an
optional ``href`` (the report behind the figure). A resolver answers a ``SourceValue``: the
``value`` (``Decimal``), or ``None`` with a stable ``reason`` code, a sentence and an optional
``action`` (``map_costs``: the fixed-cost accounts must be mapped first).

``SourceContext(organisation, start, end, book="accounting")`` is one period of one organisation:
``ctx.value(code)`` resolves a source once per context (memoised), inside the organisation's
tenant context; related figures share one query (``ctx.memo``: the profit and loss figures, the
sales facts, the stock snapshots).

The catalogue (definitions also in ``docs/analytics/kpis.md``):

- ``revenue`` / ``cogs`` — the **Revenue** and **Cost of sales** sections of the profit and loss
  for the period (``reports.statements.pnl_figures``: posted entries, the book), credit and debit
  positive respectively — the figures tie to the P&L;
- ``item_revenue`` / ``item_cogs`` — Σ ``revenue_base`` / ``cogs_base`` of the H-09 sales facts
  in the period (every sales line with an item; cost corrections included);
- ``units_sold`` — Σ ``qty_base`` of the sales facts of **tracked** items (base units, net of
  returns and voids);
- ``avg_inventory_value`` — Σ daily closing stock values (H-10 snapshots) over the period ÷ its
  days (a day without a row is 0) — H-10's average inventory value, for the whole organisation;
- ``on_hand_value`` — the closing stock value of the period's last day;
- ``opening_units`` — tracked stock on hand at the close of the day before the period;
- ``units_received`` — Σ base quantity of receipts and assembly receipts dated in the period (a
  reversal has the same type and the opposite sign, so they net; transfers move stock between
  locations and are not receipts of the organisation);
- ``stockout_days`` / ``stock_days`` — over the item × location pairs with a snapshot row in the
  period or on the day before it: counted days run from the period start (or the pair's first
  row in the period when it had nothing the day before) to the period end; a counted day with no
  row or a quantity of 0 or less is a stock-out day;
- ``days`` — calendar days of the period;
- ``fixed_costs`` — the net movement (debits − credits) in the period of the accounts mapped as
  fixed costs (``KpiCostAccount``: accounts with their sub-accounts, and account groups by
  sub-type); **n/a until something is mapped** (reason ``kpis.fixed_costs_unmapped``, action
  ``map_costs``);
- ``variable_costs`` — ``cogs`` + the net movement of the accounts mapped as variable costs that
  are not already in cost of sales (no double count); cost of sales alone when nothing is mapped.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import connection, transaction
from django.db.models import Q, Sum
from django.utils.functional import Promise
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.tenancy.context import org_context

ZERO = Decimal("0")
MONEY_ZERO = Decimal("0.00")
ONE_DAY = dt.timedelta(days=1)

UNMAPPED = "kpis.fixed_costs_unmapped"
MAP_COSTS = "map_costs"


class SourceError(LookupError):
    """An unknown data-source code, or a code registered twice with another definition."""


@dataclass(frozen=True)
class SourceValue:
    value: Decimal | None
    reason: str | None = None
    message: str = ""
    action: str | None = None

    @property
    def available(self) -> bool:
        return self.value is not None


@dataclass
class SourceContext:
    organisation: Any
    start: dt.date
    end: dt.date
    book: str = "accounting"
    #: Figures that don't depend on the period (the chart, the cost mapping) and batches computed
    #: for several periods at once — shared by the contexts of one evaluation (``prefetch``).
    shared: dict[str, Any] = field(default_factory=dict, repr=False)
    _values: dict[str, SourceValue] = field(default_factory=dict, repr=False)
    _memo: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def value(self, code: str) -> SourceValue:
        """The source's value for this period (resolved once)."""
        if code not in self._values:
            source = get_source(code)
            with org_context(self.organisation):
                self._values[code] = source.resolver(self)
        return self._values[code]

    def memo(self, key: str, compute: Callable[[], Any]) -> Any:
        if key not in self._memo:
            self._memo[key] = compute()
        return self._memo[key]

    def shared_memo(self, key: str, compute: Callable[[], Any]) -> Any:
        if key not in self.shared:
            self.shared[key] = compute()
        return self.shared[key]


Resolver = Callable[[SourceContext], SourceValue]


@dataclass(frozen=True)
class KpiDataSource:
    code: str
    label: Promise | str
    description: Promise | str
    unit: str
    resolver: Resolver
    href: Callable[[SourceContext], str | None] | None = None

    def link(self, ctx: SourceContext) -> str | None:
        return self.href(ctx) if self.href is not None else None


#: Every registered source by code.
SOURCES: dict[str, KpiDataSource] = {}


def register_source(source: KpiDataSource) -> KpiDataSource:
    """Add a source to the catalogue (idempotent for the same definition)."""
    known = SOURCES.get(source.code)
    if known is not None and known != source:
        raise SourceError(f"Data source {source.code!r} is already registered.")
    SOURCES[source.code] = source
    return source


def get_source(code: str) -> KpiDataSource:
    try:
        return SOURCES[code]
    except KeyError:
        raise SourceError(f"Unknown KPI data source {code!r}.") from None


# ---- profit and loss --------------------------------------------------------------------------


def chart(ctx: SourceContext) -> list[tuple[int, int | None, str, str, str]]:
    """The organisation's live accounts as ``(id, parent id, type, sub-type, code)`` (one query
    per evaluation, no model instances)."""
    from numo9.ledger.models import Account

    def compute() -> list[tuple[int, int | None, str, str, str]]:
        rows = Account._base_manager.filter(
            organisation_id=ctx.organisation.pk, deleted_at__isnull=True
        ).values_list("pk", "parent_id", "type", "subtype", "code")
        return [tuple(r) for r in rows]  # type: ignore[misc]

    found: list[tuple[int, int | None, str, str, str]] = ctx.shared_memo("chart", compute)
    return found


def pnl_batch(ctx: SourceContext, periods: Iterable[tuple[dt.date, dt.date]]) -> None:
    """The profit-and-loss sections of several periods in **one** ledger query (the figures of
    ``reports.statements.pnl_figures``: its sections, sub-types and signs, posted lines of the
    book), stored for the contexts of the evaluation."""
    from numo9.reports.aggregation import period_movements
    from numo9.reports.parameters import DateRange
    from numo9.reports.statements import PNL_SECTIONS, PNL_TYPES

    spans = [p for p in dict.fromkeys(periods) if p not in ctx.shared.setdefault("pnl", {})]
    if not spans:
        return
    accounts = [(pk, subtype) for pk, _parent, kind, subtype, _code in chart(ctx)
                if kind in PNL_TYPES]  # fmt: skip
    with org_context(ctx.organisation):
        moves = period_movements(
            [DateRange(start, end) for start, end in spans],
            book=ctx.book,
            accounts=[pk for pk, _subtype in accounts],
        )
    for index, span in enumerate(spans):
        totals = {key: MONEY_ZERO for key, *_rest in PNL_SECTIONS}
        for pk, subtype in accounts:
            figures = moves.get(pk)
            if figures is None:
                continue
            for key, _name, subtypes, sign in PNL_SECTIONS:
                if subtype in subtypes:
                    totals[key] += sign * figures[index]
                    break
        ctx.shared["pnl"][span] = totals


def _pnl(ctx: SourceContext) -> dict[str, Decimal]:
    pnl_batch(ctx, [(ctx.start, ctx.end)])
    found: dict[str, Decimal] = ctx.shared["pnl"][(ctx.start, ctx.end)]
    return found


def _pnl_href(ctx: SourceContext) -> str:
    return (
        f"/o/{ctx.organisation.public_id}/reports/profit-and-loss?preset=custom"
        f"&date_from={ctx.start.isoformat()}&date_to={ctx.end.isoformat()}"
    )


def _revenue(ctx: SourceContext) -> SourceValue:
    return SourceValue(_pnl(ctx).get("revenue", MONEY_ZERO))


def _cogs(ctx: SourceContext) -> SourceValue:
    return SourceValue(_pnl(ctx).get("cost_of_sales", MONEY_ZERO))


# ---- sales facts ------------------------------------------------------------------------------


def _facts(ctx: SourceContext) -> dict[str, Decimal]:
    def compute() -> dict[str, Decimal]:
        from numo9.inventory.analytics_models import SalesItemFact

        found = SalesItemFact._base_manager.filter(
            organisation_id=ctx.organisation.pk, date__gte=ctx.start, date__lte=ctx.end
        ).aggregate(
            revenue=Sum("revenue_base"),
            cogs=Sum("cogs_base"),
            units=Sum("qty_base", filter=Q(item_type="tracked")),
        )
        return {k: Decimal(v) if v is not None else ZERO for k, v in found.items()}

    found: dict[str, Decimal] = ctx.memo("facts", compute)
    return found


def _movement_href(ctx: SourceContext) -> str:
    return f"/o/{ctx.organisation.public_id}/inventory/analytics/movement"


def _best_sellers_href(ctx: SourceContext) -> str:
    return (
        f"/o/{ctx.organisation.public_id}/inventory/analytics/best-sellers"
        f"?from={ctx.start.isoformat()}&to={ctx.end.isoformat()}"
    )


# ---- stock snapshots --------------------------------------------------------------------------

#: One period: Σ daily values, the closing value, the opening units and the counted / stocked
#: item × location days (module docstring) — one pass, one aggregate per pair (a materialised CTE
#: scanned five times was 6× slower on the perf fixture). Static date bounds: the monthly
#: partitions are pruned and the primary key's (organisation, date, …) order is used.
SNAPSHOT_SQL = """
SELECT COALESCE(SUM(value_days), 0), COALESCE(SUM(closing), 0), COALESCE(SUM(opening), 0),
       COALESCE(SUM(%(end)s::date - first_day + 1), 0), COALESCE(SUM(stocked), 0)
FROM (
    SELECT GREATEST(MIN(date), %(start)s::date) AS first_day,
           COUNT(*) FILTER (WHERE date >= %(start)s::date AND qty > 0) AS stocked,
           SUM(value) FILTER (WHERE date >= %(start)s::date) AS value_days,
           SUM(value) FILTER (WHERE date = %(end)s::date) AS closing,
           SUM(qty) FILTER (WHERE date = %(before)s::date) AS opening
    FROM inventory_stockdailysnapshot
    WHERE organisation_id = %(org)s AND date BETWEEN %(before)s AND %(end)s
    GROUP BY item_id, location_id
) per_pair
"""


def snapshot_batch(ctx: SourceContext, periods: Iterable[tuple[dt.date, dt.date]]) -> None:
    """The snapshot figures of several periods in one transaction (the snapshots must be complete
    for them: ``snapshots.ensure`` / ``evaluation.prepare``), stored for the contexts of the
    evaluation. One statement per period: a single range join over every period defeats the
    partition pruning and is slower (measured)."""
    done = ctx.shared.setdefault("snapshots", {})
    spans = [p for p in dict.fromkeys(periods) if p not in done]
    if not spans:
        return
    with org_context(ctx.organisation), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SET LOCAL jit = off")  # short aggregates (H-09-T12)
        for start, end in spans:
            params = {"org": ctx.organisation.pk, "before": start - ONE_DAY, "start": start,
                      "end": end}  # fmt: skip
            cursor.execute(SNAPSHOT_SQL, params)
            total, closing, opening, counted, stocked = cursor.fetchone()
            done[(start, end)] = {
                "value_days": Decimal(total),
                "closing_value": Decimal(closing),
                "opening_units": Decimal(opening),
                "stock_days": Decimal(counted),
                "stockout_days": Decimal(counted) - Decimal(stocked),
            }


def _snapshots(ctx: SourceContext) -> dict[str, Decimal]:
    span = (ctx.start, ctx.end)
    if span not in ctx.shared.get("snapshots", {}):
        from numo9.inventory import snapshots

        snapshots.ensure(ctx.organisation, ctx.start - ONE_DAY, ctx.end)
        snapshot_batch(ctx, [span])
    found: dict[str, Decimal] = ctx.shared["snapshots"][span]
    return found


def _avg_inventory(ctx: SourceContext) -> SourceValue:
    return SourceValue(_snapshots(ctx)["value_days"] / ctx.days)


def _units_received(ctx: SourceContext) -> SourceValue:
    from numo9.inventory.models import MovementType, StockMovement

    found = StockMovement._base_manager.filter(
        organisation_id=ctx.organisation.pk,
        date__gte=ctx.start,
        date__lte=ctx.end,
        type__in=(MovementType.RECEIPT, MovementType.ASSEMBLY_RECEIPT),
    ).aggregate(qty=Sum("base_qty"))["qty"]
    return SourceValue(Decimal(found) if found is not None else ZERO)


# ---- mapped cost accounts ---------------------------------------------------------------------


def mapped_accounts(organisation: Any, kind: str) -> tuple[list[Any], bool]:
    """The live accounts mapped as ``kind`` (accounts with their sub-accounts, plus every
    account of a mapped sub-type) and whether anything at all is mapped for that kind."""
    from numo9.ledger.models import Account

    ctx = SourceContext(organisation, dt.date.min, dt.date.min)
    ids, mapped = _mapped_ids(ctx, kind)
    rows = Account._base_manager.filter(
        organisation_id=organisation.pk, pk__in=[pk for pk, _subtype in ids]
    )
    return sorted(rows, key=lambda a: a.code), mapped


def _mapped_ids(ctx: SourceContext, kind: str) -> tuple[list[tuple[int, str]], bool]:
    """``([(account id, sub-type)], anything mapped)`` for ``kind`` — once per evaluation."""

    def compute() -> tuple[list[tuple[int, str]], bool]:
        from .models import KpiCostAccount

        rows = list(
            KpiCostAccount._base_manager.filter(
                organisation_id=ctx.organisation.pk, kind=kind, deleted_at__isnull=True
            ).values_list("account_id", "subtype")
        )
        if not rows:
            return [], False
        chosen = {account for account, _subtype in rows if account is not None}
        subtypes = {subtype for _account, subtype in rows if subtype}
        accounts = chart(ctx)
        children: dict[int | None, list[tuple[int, int | None, str, str, str]]] = {}
        for row in accounts:
            children.setdefault(row[1], []).append(row)
        found: dict[int, str] = {}
        stack = [r for r in accounts if r[0] in chosen or r[3] in subtypes]
        while stack:
            row = stack.pop()
            if row[0] in found:
                continue
            found[row[0]] = row[3]
            stack.extend(children.get(row[0], []))
        return sorted(found.items()), True

    result: tuple[list[tuple[int, str]], bool] = ctx.shared_memo(f"mapped:{kind}", compute)
    return result


def _net_movement(ctx: SourceContext, ids: Iterable[int]) -> Decimal:
    from numo9.reports.aggregation import period_movements
    from numo9.reports.parameters import DateRange

    ids = list(ids)
    if not ids:
        return MONEY_ZERO
    movements = period_movements([DateRange(ctx.start, ctx.end)], book=ctx.book, accounts=ids)
    return sum((values[0] for values in movements.values()), MONEY_ZERO)


def _fixed_costs(ctx: SourceContext) -> SourceValue:
    accounts, mapped = _mapped_ids(ctx, "fixed")
    if not mapped:
        return SourceValue(
            None,
            UNMAPPED,
            _("Fixed-cost accounts aren't mapped yet."),
            MAP_COSTS,
        )
    return SourceValue(_net_movement(ctx, [pk for pk, _subtype in accounts]))


def _variable_costs(ctx: SourceContext) -> SourceValue:
    cogs = ctx.value("cogs").value or MONEY_ZERO
    accounts, _mapped = _mapped_ids(ctx, "variable")
    extra = [pk for pk, subtype in accounts if subtype != "cost_of_sales"]
    return SourceValue(cogs + _net_movement(ctx, extra))


# ---- the catalogue ----------------------------------------------------------------------------


def _simple(getter: Callable[[SourceContext], Decimal]) -> Resolver:
    return lambda ctx: SourceValue(getter(ctx))


CATALOGUE: tuple[KpiDataSource, ...] = (
    KpiDataSource(
        "revenue",
        gettext_lazy("Revenue"),
        gettext_lazy("Revenue section of the profit and loss for the period."),
        "CAD",
        _revenue,
        _pnl_href,
    ),
    KpiDataSource(
        "cogs",
        gettext_lazy("Cost of sales"),
        gettext_lazy("Cost of sales section of the profit and loss for the period."),
        "CAD",
        _cogs,
        _pnl_href,
    ),
    KpiDataSource(
        "item_revenue",
        gettext_lazy("Item revenue"),
        gettext_lazy("Net revenue of sales lines with an item in the period."),
        "CAD",
        _simple(lambda ctx: _facts(ctx)["revenue"]),
        _best_sellers_href,
    ),
    KpiDataSource(
        "item_cogs",
        gettext_lazy("Item cost of goods sold"),
        gettext_lazy("Cost of goods sold of sales lines with an item, cost corrections included."),
        "CAD",
        _simple(lambda ctx: _facts(ctx)["cogs"]),
        _best_sellers_href,
    ),
    KpiDataSource(
        "units_sold",
        gettext_lazy("Units sold"),
        gettext_lazy("Net quantity of tracked stock sold, in base units, net of returns."),
        "units",
        _simple(lambda ctx: _facts(ctx)["units"]),
        _best_sellers_href,
    ),
    KpiDataSource(
        "avg_inventory_value",
        gettext_lazy("Average inventory value"),
        gettext_lazy("Average of the daily closing stock values over the period."),
        "CAD",
        _avg_inventory,
        _movement_href,
    ),
    KpiDataSource(
        "on_hand_value",
        gettext_lazy("Stock value on hand"),
        gettext_lazy("Closing stock value on the last day of the period."),
        "CAD",
        _simple(lambda ctx: _snapshots(ctx)["closing_value"]),
        _movement_href,
    ),
    KpiDataSource(
        "opening_units",
        gettext_lazy("Opening units on hand"),
        gettext_lazy("Tracked stock on hand at the close of the day before the period."),
        "units",
        _simple(lambda ctx: _snapshots(ctx)["opening_units"]),
        _movement_href,
    ),
    KpiDataSource(
        "units_received",
        gettext_lazy("Units received"),
        gettext_lazy("Receipts and assembly receipts in the period, net of reversals."),
        "units",
        _units_received,
        _movement_href,
    ),
    KpiDataSource(
        "stockout_days",
        gettext_lazy("Stock-out days"),
        gettext_lazy("Item × location days with nothing on hand in the period."),
        "item-days",
        _simple(lambda ctx: _snapshots(ctx)["stockout_days"]),
        _movement_href,
    ),
    KpiDataSource(
        "stock_days",
        gettext_lazy("Item × location days"),
        gettext_lazy("Item × location days counted for the stock-out rate."),
        "item-days",
        _simple(lambda ctx: _snapshots(ctx)["stock_days"]),
        _movement_href,
    ),
    KpiDataSource(
        "days",
        gettext_lazy("Days in the period"),
        gettext_lazy("Calendar days of the period."),
        "days",
        _simple(lambda ctx: Decimal(ctx.days)),
    ),
    KpiDataSource(
        "fixed_costs",
        gettext_lazy("Fixed costs"),
        gettext_lazy("Net movement of the accounts mapped as fixed costs."),
        "CAD",
        _fixed_costs,
        _pnl_href,
    ),
    KpiDataSource(
        "variable_costs",
        gettext_lazy("Variable costs"),
        gettext_lazy("Cost of sales plus the accounts mapped as variable costs."),
        "CAD",
        _variable_costs,
        _pnl_href,
    ),
)


def register_catalogue() -> None:
    """Register Numo9's sources (``KpisConfig.ready``)."""
    for source in CATALOGUE:
        register_source(source)
