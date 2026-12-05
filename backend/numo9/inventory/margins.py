"""COGS-to-profit margins (H-12-T04; definitions in ``docs/user-guide/pricing.md``).

``margins(organisation, MarginQuery)`` aggregates the ``SalesItemFact`` snapshot (H-09) over a
period and turns gross profit into **contribution margin** with the organisation's variable cost
rules (``VariableCostRule``, H-12-T02):

1. one SQL statement sums quantity, revenue and COGS per **item × group × rule segment** — the
   group is the item (``sku``), the fact's category, location or customer; the period is cut into
   segments at every date a variable cost rule starts or ends, so each segment has one set of rules
   in force;
2. per item and segment the rules are resolved (``RuleBook``): for each kind (freight-out,
   commissions, payment processing, packaging, other) the item's rule, else the rule of the item's
   nearest category (its own, then each parent), else the organisation's; their costs add up
   (amount × units, % × revenue, % × COGS);
3. per group: units, revenue, COGS, **gross profit** = revenue − COGS, the other **variable costs**
   per kind (each rounded to the cent; their total is the sum of the rounded kinds, so the waterfall
   adds up), and through the Formula Registry (H-11; keys of ``pricing_formulas``, resolved for the
   organisation on the period's last day): **CM** = ``inventory.contribution_margin(R, C, V)``,
   **CM %** = ``inventory.cm_ratio(CM, R)`` × 100 and **GM %** =
   ``inventory.gross_margin_pct(R, C)`` — both percentages only for revenue above 0 (else None,
   "not defined"); **per unit** figures (average price, gross profit, CM) for units above 0.

Totals add the rows' rounded figures (the pivot's footer equals the column sums). Fixed costs are
never part of it (Management KPIs, H-13). Credit notes count negative (units, revenue, COGS and the
variable costs that follow them); cost corrections move COGS only. Items other than tracked stock
carry no COGS in the facts: their rows are marked ``costed`` False (the screen shows COGS "n/a").

Every figure is in the organisation's base currency, rounded half-up: money to the cent,
percentages to 0.1, per-unit to the cent.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import connection, transaction

from numo9.formulas import services as formulas
from numo9.tenancy.context import org_context

from .pricing_formulas import CM_KEY, CM_RATIO_KEY, GM_PCT_KEY
from .pricing_models import CostScope, VariableCostKind, VariableCostRule

GROUPS = ("sku", "category", "location", "customer")
KINDS = tuple(VariableCostKind.values)
CENT = Decimal("0.01")
TENTH = Decimal("0.1")
ZERO = Decimal("0.00")
COSTED_TYPE = "tracked"
_DAY = dt.timedelta(days=1)


class MarginError(ValueError):
    """A query the service refuses (``field`` names the parameter)."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


def money(value: Any) -> Decimal:
    return Decimal(value if value is not None else 0).quantize(CENT, rounding=ROUND_HALF_UP)


def _tenth(value: Decimal) -> Decimal:
    return value.quantize(TENTH, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class MarginQuery:
    date_from: dt.date
    date_to: dt.date
    group: str = "sku"
    category_id: int | None = None
    location_id: int | None = None
    customer_id: int | None = None
    item_ids: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if self.group not in GROUPS:
            raise MarginError("group", f"group must be one of {', '.join(GROUPS)}")
        if self.date_to < self.date_from:
            raise MarginError("date_to", "the period ends before it starts")


# ---- variable cost rules --------------------------------------------------------------------


class RuleBook:
    """The organisation's live variable cost rules, resolved per item and day (module docstring,
    step 2). ``costs(item_id, day, qty, revenue, cogs)`` → ``{kind: cost}`` (unrounded)."""

    def __init__(self, organisation: Any, *, date_from: dt.date, date_to: dt.date) -> None:
        from numo9.items.models import Item, ItemCategory

        with org_context(organisation):
            rules = list(
                VariableCostRule.objects.filter(
                    deleted_at__isnull=True, effective_from__lte=date_to
                )
                .exclude(effective_to__lt=date_from)
                .order_by("effective_from", "pk")
            )
            self._paths = dict(
                ItemCategory._base_manager.filter(organisation_id=organisation.pk).values_list(
                    "pk", "path"
                )
            )
        self._item_category: dict[int, int | None] = {}
        self._category_by_path = {path: pk for pk, path in self._paths.items()}
        self._rules: dict[tuple[str, int | None], list[VariableCostRule]] = defaultdict(list)
        for rule in rules:
            self._rules[(rule.scope, rule.target_id)].append(rule)
        self._item_model = Item
        self._organisation = organisation
        self.rules = rules
        self._cache: dict[tuple[int, dt.date], list[VariableCostRule]] = {}

    def boundaries(self, date_from: dt.date, date_to: dt.date) -> list[dt.date]:
        """Days inside (date_from, date_to] on which the set of rules in force changes."""
        days: set[dt.date] = set()
        for rule in self.rules:
            days.add(rule.effective_from)
            if rule.effective_to is not None:
                days.add(rule.effective_to + _DAY)
        return sorted(d for d in days if date_from < d <= date_to)

    def load_items(self, item_ids: Iterable[int]) -> None:
        wanted = [i for i in set(item_ids) if i not in self._item_category]
        if not wanted:
            return
        with org_context(self._organisation):
            found = dict(
                self._item_model._base_manager.filter(pk__in=wanted).values_list(
                    "pk", "category_id"
                )
            )
        for item_id in wanted:
            self._item_category[item_id] = found.get(item_id)

    def _category_chain(self, item_id: int) -> list[int]:
        """The item's category and its parents, nearest first."""
        category = self._item_category.get(item_id)
        if category is None:
            return []
        path = self._paths.get(category, "")
        chain = []
        segments = [s for s in path.split("/") if s]
        for depth in range(len(segments), 0, -1):
            prefix = "/".join(segments[:depth]) + "/"
            pk = self._category_by_path.get(prefix)
            if pk is not None:
                chain.append(pk)
        return chain or [category]

    def rules_for(self, item_id: int, day: dt.date) -> list[VariableCostRule]:
        """One rule per kind in force on ``day`` for the item (most specific scope wins)."""
        key = (item_id, day)
        if key in self._cache:
            return self._cache[key]
        self.load_items([item_id])
        chosen: dict[str, VariableCostRule] = {}
        targets: list[tuple[str, int | None]] = [(CostScope.ITEM, item_id)]
        targets += [(CostScope.CATEGORY, c) for c in self._category_chain(item_id)]
        targets.append((CostScope.ORGANISATION, None))
        for scope, target in targets:
            for rule in self._rules.get((scope, target), ()):
                if rule.kind not in chosen and rule.covers(day):
                    chosen[rule.kind] = rule
        found = [chosen[k] for k in KINDS if k in chosen]
        self._cache[key] = found
        return found

    def costs(
        self, item_id: int, day: dt.date, qty: Decimal, revenue: Decimal, cogs: Decimal
    ) -> dict[str, Decimal]:
        out: dict[str, Decimal] = {}
        for rule in self.rules_for(item_id, day):
            out[rule.kind] = out.get(rule.kind, Decimal(0)) + rule.cost(qty, revenue, cogs)
        return out


# ---- the figures ----------------------------------------------------------------------------


@dataclass
class MarginRow:
    key: int | None
    code: str
    name: str
    units: Decimal = Decimal(0)
    revenue: Decimal = ZERO
    cogs: Decimal = ZERO
    costs: dict[str, Decimal] = field(default_factory=dict)
    costed: bool = False
    item_ids: set[int] = field(default_factory=set)
    gross_profit: Decimal = ZERO
    gm_pct: Decimal | None = None
    variable_costs: Decimal = ZERO
    cm: Decimal = ZERO
    cm_pct: Decimal | None = None
    price_per_unit: Decimal | None = None
    gp_per_unit: Decimal | None = None
    cm_per_unit: Decimal | None = None


@dataclass(frozen=True)
class Formulas:
    cm: Any
    cm_ratio: Any
    gm_pct: Any

    @classmethod
    def resolve(cls, organisation: Any, on: dt.date) -> Formulas:
        return cls(
            formulas.require(CM_KEY, organisation=organisation, on=on),
            formulas.require(CM_RATIO_KEY, organisation=organisation, on=on),
            formulas.require(GM_PCT_KEY, organisation=organisation, on=on),
        )

    def refs(self) -> dict[str, dict[str, Any]]:
        return {f.key: formulas.version_ref(f) for f in (self.cm, self.cm_ratio, self.gm_pct)}

    def finish(self, row: MarginRow) -> MarginRow:
        """Gross profit, CM and the ratios of a row whose sums are set (module docstring)."""
        row.revenue, row.cogs = money(row.revenue), money(row.cogs)
        row.costs = {k: money(v) for k, v in row.costs.items()}
        row.variable_costs = sum(row.costs.values(), ZERO)
        row.gross_profit = row.revenue - row.cogs
        cm = formulas.evaluate_version(
            self.cm, {"R": row.revenue, "C": row.cogs, "V": row.variable_costs}
        ).value
        row.cm = money(cm)
        if row.revenue > 0:
            ratio = formulas.evaluate_version(self.cm_ratio, {"CM": row.cm, "R": row.revenue})
            row.cm_pct = _tenth(ratio.value * 100)
            gm = formulas.evaluate_version(self.gm_pct, {"R": row.revenue, "C": row.cogs})
            row.gm_pct = _tenth(gm.value)
        if row.units > 0:
            row.price_per_unit = money(row.revenue / row.units)
            row.gp_per_unit = money(row.gross_profit / row.units)
            row.cm_per_unit = money(row.cm / row.units)
        return row


@dataclass
class MarginResult:
    query: MarginQuery
    rows: list[MarginRow]
    totals: MarginRow
    formulas: dict[str, dict[str, Any]]


_DIMENSION = {
    "sku": "f.item_id",
    "category": "f.category_id",
    "location": "f.location_id",
    "customer": "f.customer_id",
}


def _sql(
    organisation_id: int, query: MarginQuery, boundaries: Sequence[dt.date]
) -> tuple[str, list[Any]]:
    params: list[Any] = []
    segment = " + ".join(["(CASE WHEN f.date >= %s THEN 1 ELSE 0 END)"] * len(boundaries)) or "0"
    params.extend(boundaries)
    params.extend([organisation_id, query.date_from, query.date_to])
    where = ""
    if query.category_id is not None:
        where += (
            " AND f.category_id IN (SELECT c.id FROM items_itemcategory c, items_itemcategory root"
            " WHERE root.id = %s AND c.organisation_id = root.organisation_id"
            " AND c.path LIKE root.path || '%%')"
        )
        params.append(query.category_id)
    for column, value in (
        ("f.location_id", query.location_id),
        ("f.customer_id", query.customer_id),
    ):
        if value is not None:
            where += f" AND {column} = %s"
            params.append(value)
    if query.item_ids:
        where += " AND f.item_id = ANY(%s)"
        params.append(list(query.item_ids))
    sql = (
        f"SELECT f.item_id, {_DIMENSION[query.group]}, {segment}, i.type,"  # noqa: S608 — fixed fragments
        " SUM(f.qty_base), SUM(f.revenue_base), SUM(f.cogs_base)"
        " FROM inventory_salesitemfact f JOIN items_item i ON i.id = f.item_id"
        " WHERE f.organisation_id = %s AND f.date BETWEEN %s AND %s" + where +
        " GROUP BY 1, 2, 3, 4"
    )  # fmt: skip
    return sql, params


def _labels(organisation: Any, group: str, keys: set[int]) -> dict[int, tuple[str, str]]:
    from numo9.contacts.models import Contact
    from numo9.items.models import Item, ItemCategory

    from .models import Location

    if not keys:
        return {}
    with org_context(organisation):
        if group == "sku":
            rows = Item._base_manager.filter(pk__in=keys).values_list("pk", "code", "name")
            return {pk: (code, name) for pk, code, name in rows}
        if group == "category":
            cats = ItemCategory._base_manager.filter(pk__in=keys).values_list("pk", "name")
            return {pk: ("", name) for pk, name in cats}
        if group == "location":
            locs = Location._base_manager.filter(pk__in=keys).values_list("pk", "code", "name")
            return {pk: (code, name) for pk, code, name in locs}
        contacts = Contact._base_manager.filter(pk__in=keys)
        return {c.pk: ("", c.display_name) for c in contacts}


def _segment_starts(query: MarginQuery, boundaries: list[dt.date]) -> list[dt.date]:
    return [query.date_from, *boundaries]


def margins(organisation: Any, query: MarginQuery) -> MarginResult:
    """The margins of ``query`` grouped as asked (module docstring)."""
    book = RuleBook(organisation, date_from=query.date_from, date_to=query.date_to)
    boundaries = book.boundaries(query.date_from, query.date_to)
    starts = _segment_starts(query, boundaries)
    sql, params = _sql(organisation.pk, query, boundaries)
    with org_context(organisation), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SET LOCAL jit = off")
        cursor.execute(sql, params)
        fetched = cursor.fetchall()
    book.load_items(r[0] for r in fetched)
    groups: dict[int | None, MarginRow] = {}
    for item_id, key, segment, item_type, qty, revenue, cogs in fetched:
        row = groups.get(key)
        if row is None:
            row = groups[key] = MarginRow(key=key, code="", name="")
        qty, revenue, cogs = Decimal(qty), Decimal(revenue), Decimal(cogs)
        row.units += qty
        row.revenue += revenue
        row.cogs += cogs
        row.item_ids.add(item_id)
        row.costed = row.costed or item_type == COSTED_TYPE
        for kind, cost in book.costs(item_id, starts[int(segment)], qty, revenue, cogs).items():
            row.costs[kind] = row.costs.get(kind, Decimal(0)) + cost
    used = Formulas.resolve(organisation, query.date_to)
    labels = _labels(organisation, query.group, {k for k in groups if k is not None})
    rows = []
    for key, row in groups.items():
        row.code, row.name = labels.get(key, ("", "")) if key is not None else ("", "")
        rows.append(used.finish(row))
    rows.sort(key=lambda r: (-r.revenue, r.code, r.name, r.key or 0))
    totals = MarginRow(key=None, code="", name="")
    for row in rows:
        totals.units += row.units
        totals.revenue += row.revenue
        totals.cogs += row.cogs
        totals.costed = totals.costed or row.costed
        totals.item_ids |= row.item_ids
        for kind, cost in row.costs.items():
            totals.costs[kind] = totals.costs.get(kind, ZERO) + cost
    return MarginResult(query, rows, used.finish(totals), used.refs())


def waterfall(totals: MarginRow) -> list[dict[str, Any]]:
    """Revenue → COGS → gross profit → each variable cost kind → CM: the chart's steps."""
    steps: list[dict[str, Any]] = [
        {"step": "revenue", "kind": "total", "amount": totals.revenue},
        {"step": "cogs", "kind": "cost", "amount": -totals.cogs},
        {"step": "gross_profit", "kind": "total", "amount": totals.gross_profit},
    ]
    for kind in KINDS:
        if kind in totals.costs:
            steps.append({"step": kind, "kind": "cost", "amount": -totals.costs[kind]})
    steps.append({"step": "contribution_margin", "kind": "total", "amount": totals.cm})
    return steps
