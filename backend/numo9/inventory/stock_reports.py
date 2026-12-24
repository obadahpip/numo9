"""Stock reports in the K-01 report engine (H-07-T06 … T08): category ``inventory``, gated by
``inventory.items.read`` and ``inventory.stock.view``; no ``book`` parameter — inventory isn't
book-specific, so the runner hides its book switch. Screens, PDF / XLSX / CSV exports, layouts
and notes come from the shared runner (``/o/<org>/reports/<slug>``, K-01). Registered from
``InventoryConfig.ready``. Quantities are in the items' base units.

Common parameters: ``location`` (a location's id; empty = every location) and ``group_by``.

**Inventory valuation** (``inventory_valuation``, H-07-T06) — as at ``as_of`` (default today):
per item (or category, or location) the quantity (Σ movement quantities up to the date), the
value (Σ movement total costs: what the movements posted to Inventory — H-04 / H-05) and the unit
cost (value ÷ quantity). A text row names the **costing method** in force at the date (moving
average or FIFO, per location when location costing is on); grouped by item each row's label
carries it too. Totals — the **tie-out footer**: *Total stock value*; for every location, *GL
inventory balance* (the accounting-book balance of the inventory accounts at the date,
``numo9.inventory.tieout``) and *Difference*, which is 0.00 because every movement with value
posts its journal in the same transaction; any difference is an ``error`` alert (red banner) — the
books were changed around the stock (H-04-T17). With a location filter the footer has the total
only (the GL isn't kept per location).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.reports.engine import (
    Column,
    ParamSpec,
    ReportDefinition,
    ReportError,
    ReportRow,
    register,
)

from .models import CostingMethod, Location, StockMovement

FEATURE = "inventory.items.read"
PERMISSION = "inventory.stock.view"
CATEGORY = "inventory"


class StockReport(ReportDefinition):
    """A stock report: category inventory, gated by the Inventory product, not book-specific."""

    category = CATEGORY
    feature = FEATURE
    permission = PERMISSION
    book_specific = False


ZERO = Decimal("0.00")
QTY_ZERO = Decimal(0)
GROUPS = ("item", "category", "location")


def location_filter(organisation: Any, ref: str | None) -> Location | None:
    """The ``location`` parameter: a location id (or code) of the organisation; empty = all."""
    if not ref:
        return None
    rows = Location._base_manager.filter(organisation_id=organisation.pk, deleted_at__isnull=True)
    try:
        found = rows.filter(public_id=ref).first()
    except Exception:  # not a UUID: try the code
        found = None
    found = found or rows.filter(code__iexact=ref).first()
    if found is None:
        raise ReportError("location: there's no such location.", code="reports.param.invalid")
    return found


def item_name(item: Any) -> str:
    return f"{item.code} · {item.name}"


def category_name(item: Any) -> str:
    from numo9.items.categories import full_name

    return full_name(item.category) if item.category_id is not None else _("Uncategorised")


def group_key(group_by: str, item: Any, location: Any) -> tuple[str, str]:
    """(row key, label) of an item × location in a grouping."""
    if group_by == "category":
        if item.category_id is None:
            return "category:none", _("Uncategorised")
        return f"category:{item.category.public_id}", category_name(item)
    if group_by == "location":
        return f"location:{location.public_id}", f"{location.code} · {location.name}"
    return f"item:{item.public_id}", item_name(item)


def method_label(organisation: Any, day: dt.date) -> str:
    from .costing_settings import regime_on

    regime = regime_on(organisation, day)
    name = _("FIFO") if regime.method == CostingMethod.FIFO else _("Moving average")
    if regime.per_location:
        return _("%(method)s, per location") % {"method": name}
    return name


def _movements(organisation: Any, location: Location | None) -> Any:
    rows = StockMovement._base_manager.filter(organisation_id=organisation.pk)
    if location is not None:
        rows = rows.filter(location_id=location.pk)
    return rows


def _maps(
    organisation: Any, item_ids: set[int], location_ids: set[int]
) -> tuple[dict[int, Any], dict[int, Location]]:
    from numo9.items.models import Item

    items = {i.pk: i for i in Item._base_manager.filter(pk__in=item_ids).select_related("category")}
    locations = {loc.pk: loc for loc in Location._base_manager.filter(pk__in=location_ids)}
    return items, locations


def _sum(rows: Sequence[ReportRow], index: int) -> Decimal:
    return sum((row.values[index] or ZERO for row in rows if row.kind == "row"), ZERO)


# ---- valuation (H-07-T06) ------------------------------------------------------------------


@dataclass
class Valuation:
    as_of: dt.date
    method: str
    groups: dict[str, tuple[str, Decimal, Decimal]] = field(default_factory=dict)
    location: Location | None = None


@register
class InventoryValuationReport(StockReport):
    id = "inventory_valuation"
    slug = "inventory-valuation"
    name = gettext_lazy("Inventory valuation")
    description = gettext_lazy(
        "Stock quantity and value as at a date by item, category or location, tied to the GL."
    )
    keywords = (gettext_lazy("stock valuation"), gettext_lazy("inventory value"))
    params = (
        ParamSpec("as_of", "date"),
        ParamSpec("group_by", "choice", "item", GROUPS),
        ParamSpec("location", "text"),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column("quantity", _("Quantity"), "number"),
            Column("unit_cost", _("Unit cost")),
            Column("value", _("Value")),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> Valuation:
        from numo9.orgsettings.locks import local_date

        as_of = params.get("as_of") or local_date(organisation, timezone.now())
        params["as_of"] = as_of
        location = location_filter(organisation, params.get("location"))
        sums = list(
            _movements(organisation, location)
            .filter(date__lte=as_of)
            .values("item_id", "location_id")
            .annotate(qty=Sum("base_qty"), value=Sum("total_cost"))
            .order_by()
        )
        items, locations = _maps(
            organisation, {r["item_id"] for r in sums}, {r["location_id"] for r in sums}
        )
        data = Valuation(as_of, method_label(organisation, as_of), location=location)
        for row in sums:
            qty, value = Decimal(row["qty"] or 0), Decimal(row["value"] or 0)
            if qty == 0 and value == 0:
                continue
            item, where = items[row["item_id"]], locations[row["location_id"]]
            key, label = group_key(params["group_by"], item, where)
            _label, q, v = data.groups.get(key, (label, QTY_ZERO, ZERO))
            data.groups[key] = (label, q + qty, v + value)
        return data

    def rows(self, data: Valuation, params: dict[str, Any]) -> list[ReportRow]:
        rows = [
            ReportRow(
                key="method",
                label=_("Costing method: %(method)s") % {"method": data.method},
                kind="text",
            )
        ]
        suffix = f" — {data.method}" if params["group_by"] == "item" else ""
        for key, (label, qty, value) in sorted(data.groups.items(), key=lambda kv: kv[1][0]):
            unit = (value / qty) if qty else None
            rows.append(ReportRow(key=key, label=f"{label}{suffix}", values=[qty, unit, value]))
        return rows

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        value = _sum(rows, 2)
        totals = [
            ReportRow(
                key="total",
                label=_("Total stock value"),
                kind="total",
                values=[_sum(rows, 0), None, value],
            )
        ]
        if not params.get("location"):
            # The run is in the organisation's context (ReportDefinition.run).
            from numo9.tenancy.context import current_org

            from .tieout import tieout

            gl = sum((r.gl for r in tieout(current_org(), params["as_of"])), ZERO)
            totals += [
                ReportRow(
                    key="gl",
                    label=_("GL inventory balance"),
                    kind="total",
                    values=[None, None, gl],
                ),
                ReportRow(
                    key="difference",
                    label=_("Difference (stock value − GL)"),
                    kind="total",
                    values=[None, None, value - gl],
                ),
            ]
        return totals

    def alerts(self, organisation: Any, result: Any) -> list[dict[str, Any]]:
        difference = next((r for r in result.totals if r.key == "difference"), None)
        if difference is None or difference.values[2] == 0:
            return []
        total, gl = result.totals[0].values[2], result.totals[1].values[2]
        return [
            {
                "code": "inventory.valuation.gl_difference",
                "level": "error",
                "message": _(
                    "The stock value (%(value)s) differs from the GL inventory balance (%(gl)s). "
                    "Look for a manual journal to an inventory account or a stock journal "
                    "reversed by hand."
                )
                % {"value": f"{total:.2f}", "gl": f"{gl:.2f}"},
            }
        ]


# ---- movement summary and detail (H-07-T07) ------------------------------------------------

#: Movement types → the summary column they add to (revaluations carry value only).
TYPE_COLUMNS = {
    "receipt": 1,
    "issue": 2,
    "adjustment": 3,
    "transfer_in": 4,
    "transfer_out": 4,
    "assembly_issue": 5,
    "assembly_receipt": 5,
}
PERIOD_PARAMS = (ParamSpec("date_from", "date"), ParamSpec("date_to", "date"))


def period(organisation: Any, params: dict[str, Any]) -> tuple[dt.date, dt.date]:
    """``date_from`` … ``date_to`` (default: this month to date); refused when reversed."""
    from numo9.orgsettings.locks import local_date

    today = local_date(organisation, timezone.now())
    start = params.get("date_from") or today.replace(day=1)
    end = params.get("date_to") or today
    if end < start:
        raise ReportError("date_to is before date_from.", code="reports.param.invalid")
    params["date_from"], params["date_to"] = start, end
    return start, end


@register
class StockMovementSummaryReport(StockReport):
    """Per item (category, location): opening quantity, the period's receipts, issues,
    adjustments, transfers (in − out) and assemblies, the closing quantity and value — closing =
    opening + the period's columns (every movement counted once)."""

    id = "stock_movement_summary"
    slug = "stock-movement-summary"
    name = gettext_lazy("Stock movement summary")
    description = gettext_lazy(
        "Opening, receipts, issues, adjustments, transfers and closing stock for a period."
    )
    keywords = (gettext_lazy("stock movements"), gettext_lazy("inventory roll-forward"))
    params = (
        *PERIOD_PARAMS,
        ParamSpec("group_by", "choice", "item", GROUPS),
        ParamSpec("location", "text"),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column("opening", _("Opening"), "number"),
            Column("receipts", _("Receipts"), "number"),
            Column("issues", _("Issues"), "number"),
            Column("adjustments", _("Adjustments"), "number"),
            Column("transfers", _("Transfers"), "number"),
            Column("assemblies", _("Assemblies"), "number"),
            Column("closing", _("Closing"), "number"),
            Column("closing_value", _("Closing value")),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> dict[str, Any]:
        start, end = period(organisation, params)
        location = location_filter(organisation, params.get("location"))
        rows = _movements(organisation, location).filter(date__lte=end)
        opening = list(
            rows.filter(date__lt=start)
            .values("item_id", "location_id")
            .annotate(qty=Sum("base_qty"), value=Sum("total_cost"))
            .order_by()
        )
        moved = list(
            rows.filter(date__gte=start)
            .values("item_id", "location_id", "type")
            .annotate(qty=Sum("base_qty"), value=Sum("total_cost"))
            .order_by()
        )
        items, locations = _maps(
            organisation,
            {r["item_id"] for r in [*opening, *moved]},
            {r["location_id"] for r in [*opening, *moved]},
        )
        groups: dict[str, list[Any]] = {}

        def bucket(row: dict[str, Any]) -> list[Any]:
            key, label = group_key(
                params["group_by"], items[row["item_id"]], locations[row["location_id"]]
            )
            return groups.setdefault(key, [label, [QTY_ZERO] * 7, ZERO])

        for row in opening:
            found = bucket(row)
            found[1][0] += Decimal(row["qty"] or 0)
            found[1][6] += Decimal(row["qty"] or 0)
            found[2] += Decimal(row["value"] or 0)
        for row in moved:
            found = bucket(row)
            qty = Decimal(row["qty"] or 0)
            column = TYPE_COLUMNS.get(row["type"])
            if column is not None:
                found[1][column] += qty
            found[1][6] += qty
            found[2] += Decimal(row["value"] or 0)
        return groups

    def rows(self, data: dict[str, Any], params: dict[str, Any]) -> list[ReportRow]:
        return [
            ReportRow(key=key, label=label, values=[*qty, value])
            for key, (label, qty, value) in sorted(data.items(), key=lambda kv: kv[1][0])
            if any(qty) or value
        ]

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        sums: list[Decimal | None] = [_sum(rows, i) for i in range(8)]
        return [ReportRow(key="total", label=_("Total"), kind="total", values=sums)]


@register
class StockMovementDetailReport(StockReport):
    """Every movement of the period, per item: date, type, location, source document and
    description in the label; quantity, unit cost and value. Each item has a section heading and
    a total row; the grand total is Σ movements."""

    id = "stock_movement_detail"
    slug = "stock-movement-detail"
    name = gettext_lazy("Stock movement detail")
    description = gettext_lazy("Every stock movement of a period, by item, with its cost.")
    keywords = (gettext_lazy("stock card"), gettext_lazy("inventory transactions"))
    params = (*PERIOD_PARAMS, ParamSpec("location", "text"), ParamSpec("item", "text"))

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column("quantity", _("Quantity"), "number"),
            Column("unit_cost", _("Unit cost")),
            Column("value", _("Value")),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> list[StockMovement]:
        start, end = period(organisation, params)
        location = location_filter(organisation, params.get("location"))
        rows = (
            _movements(organisation, location)
            .filter(date__gte=start, date__lte=end)
            .select_related("item", "location")
            .order_by("item__code", "date", "pk")
        )
        ref = params.get("item")
        if ref:
            rows = rows.filter(Q(item__code__iexact=ref) | Q(item__sku__iexact=ref))
        return list(rows)

    def rows(self, data: list[StockMovement], params: dict[str, Any]) -> list[ReportRow]:
        from .models import MovementType

        rows: list[ReportRow] = []
        current: Any = None
        subtotal = [QTY_ZERO, ZERO]

        def close() -> None:
            if current is not None:
                rows.append(
                    ReportRow(
                        key=f"item:{current.public_id}:total",
                        label=_("Total %(item)s") % {"item": current.code},
                        kind="total",
                        level=1,
                        values=[subtotal[0], None, subtotal[1]],
                    )
                )

        for movement in data:
            if current is None or movement.item_id != current.pk:
                close()
                current, subtotal = movement.item, [QTY_ZERO, ZERO]
                rows.append(
                    ReportRow(
                        key=f"item:{current.public_id}", label=item_name(current), kind="section"
                    )
                )
            qty, value = Decimal(movement.base_qty), Decimal(movement.total_cost)
            subtotal = [subtotal[0] + qty, subtotal[1] + value]
            source = movement.description or movement.source_type
            label = " · ".join(
                part
                for part in (
                    movement.date.isoformat(),
                    str(MovementType(movement.type).label),
                    movement.location.code,
                    source,
                )
                if part
            )
            rows.append(
                ReportRow(
                    key=f"movement:{movement.public_id}",
                    label=label,
                    level=1,
                    values=[qty, Decimal(movement.unit_cost) if qty else None, value],
                )
            )
        close()
        return rows

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        return [
            ReportRow(
                key="total",
                label=_("Total"),
                kind="total",
                values=[_sum(rows, 0), None, _sum(rows, 2)],
            )
        ]


# ---- stock aging (H-07-T08) ----------------------------------------------------------------

#: Upper bound (days, inclusive) of each bucket; the last is open-ended.
BUCKETS: tuple[int | None, ...] = (30, 90, 180, 365, None)
BUCKET_KEYS = ("d0_30", "d31_90", "d91_180", "d181_365", "d365_plus")
MEASURES = ("value", "quantity")


def bucket_of(age: int) -> int:
    """0–30 → 0, 31–90 → 1, 91–180 → 2, 181–365 → 3, over 365 → 4 (a future date counts as 0)."""
    for index, limit in enumerate(BUCKETS):
        if limit is None or age <= limit:
            return index
    return len(BUCKETS) - 1


def allocate(
    on_hand: Decimal, arrivals: Sequence[tuple[dt.date, Decimal]]
) -> list[tuple[dt.date, Decimal]]:
    """The quantity on hand dated by the arrivals it came from, **newest first** (what is still
    on hand is what arrived last — the physical FIFO assumption); anything not covered by an
    arrival takes the oldest arrival's date."""
    left = on_hand
    found: list[tuple[dt.date, Decimal]] = []
    for day, qty in sorted(arrivals, key=lambda a: a[0], reverse=True):
        if left <= 0:
            break
        take = min(qty, left)
        found.append((day, take))
        left -= take
    if left > 0 and arrivals:
        found.append((min(a[0] for a in arrivals), left))
    return found


def split_value(value: Decimal, quantities: Sequence[Decimal]) -> list[Decimal]:
    """``value`` shared in proportion to ``quantities``, to the cent; the remainder goes to the
    largest share, so the parts always add up to ``value``."""
    total = sum(quantities, QTY_ZERO)
    if not total:
        return [ZERO for _q in quantities]
    parts = [(value * q / total).quantize(Decimal("0.01")) for q in quantities]
    remainder = value - sum(parts, ZERO)
    if remainder and parts:
        biggest = max(range(len(parts)), key=lambda i: quantities[i])
        parts[biggest] += remainder
    return parts


@register
class StockAgingReport(StockReport):
    """Stock on hand as at ``as_of`` by age: 0–30, 31–90, 91–180, 181–365 and over 365 days since
    it arrived. Under **FIFO** (organisation-wide pools, today) the open **cost layers** give the
    dates and values (``CostLayer``: receipt date, value remaining). Otherwise — moving average,
    a past date, location costing filtered by location — the quantity on hand at each item ×
    location is dated by its **arrivals** (receipts, positive adjustments, transfers in, assembly
    receipts), newest first, and the value on hand there (= the valuation) is shared across the
    buckets in proportion. ``measure`` = value (default) or quantity; the total column is the
    valuation's value (or quantity), so the report ties to the valuation report."""

    id = "stock_aging"
    slug = "stock-aging"
    name = gettext_lazy("Stock aging")
    description = gettext_lazy(
        "Stock on hand by age since it arrived: 0–30, 31–90, 91–180, 181–365 and over 365 days."
    )
    keywords = (gettext_lazy("slow-moving stock"), gettext_lazy("inventory age"))
    params = (
        ParamSpec("as_of", "date"),
        ParamSpec("group_by", "choice", "item", GROUPS),
        ParamSpec("location", "text"),
        ParamSpec("measure", "choice", "value", MEASURES),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        labels = (_("0–30 days"), _("31–90 days"), _("91–180 days"), _("181–365 days"))
        return [
            *(Column(k, str(label)) for k, label in zip(BUCKET_KEYS, labels, strict=False)),
            Column(BUCKET_KEYS[4], _("Over 365 days")),
            Column("total", _("Total")),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> dict[str, Any]:
        from numo9.orgsettings.locks import local_date

        from .costing_settings import regime_on
        from .models import CostLayer, MovementType

        today = local_date(organisation, timezone.now())
        as_of = params.get("as_of") or today
        params["as_of"] = as_of
        location = location_filter(organisation, params.get("location"))
        regime = regime_on(organisation, as_of)
        # (item id, location id) → list of (date, qty, value) pieces on hand.
        pieces: dict[tuple[int, int | None], list[tuple[dt.date, Decimal, Decimal]]] = {}
        # Organisation-wide FIFO pools can't be split by location: a location filter then dates
        # the location's on hand by its arrivals instead.
        use_layers = regime.is_fifo and as_of >= today and (location is None or regime.per_location)
        if use_layers:
            layers = CostLayer._base_manager.filter(
                organisation_id=organisation.pk, qty_remaining__gt=0
            )
            if location is not None:
                layers = layers.filter(location_id=location.pk)
            for layer in layers.order_by("item_id", "location_id", "date", "sequence"):
                pieces.setdefault((int(layer.item_id), layer.location_id), []).append(
                    (layer.date, Decimal(layer.qty_remaining), Decimal(layer.value_remaining))
                )
        if not use_layers:
            rows = _movements(organisation, location).filter(date__lte=as_of)
            held = {
                (int(r["item_id"]), int(r["location_id"])): (
                    Decimal(r["qty"] or 0),
                    Decimal(r["value"] or 0),
                )
                for r in rows.values("item_id", "location_id")
                .annotate(qty=Sum("base_qty"), value=Sum("total_cost"))
                .order_by()
            }
            arrivals: dict[tuple[int, int], list[tuple[dt.date, Decimal]]] = {}
            for item_id, location_id, day, qty in (
                rows.filter(base_qty__gt=0)
                .exclude(type=MovementType.REVALUATION)
                .values_list("item_id", "location_id", "date", "base_qty")
            ):
                arrivals.setdefault((int(item_id), int(location_id)), []).append(
                    (day, Decimal(qty))
                )
            for pair, (qty, value) in held.items():
                if qty <= 0:
                    continue
                dated = allocate(qty, arrivals.get(pair, [(as_of, qty)]))
                values = split_value(value, [q for _d, q in dated])
                pieces[pair] = [(d, q, v) for (d, q), v in zip(dated, values, strict=True)]
        items, locations = _maps(
            organisation,
            {k[0] for k in pieces},
            {k[1] for k in pieces if k[1] is not None},
        )
        groups: dict[str, list[Any]] = {}
        quantity = params["measure"] == "quantity"
        for (item_id, location_id), parts in pieces.items():
            item = items[item_id]
            where = locations.get(location_id) if location_id is not None else None
            if where is None and params["group_by"] == "location":
                group, label = "location:all", _("All locations (organisation-wide costing)")
            else:
                group, label = group_key(params["group_by"], item, where)
            found = groups.setdefault(group, [label, [ZERO] * 5])
            for day, qty, value in parts:
                found[1][bucket_of((as_of - day).days)] += qty if quantity else value
        return groups

    def rows(self, data: dict[str, Any], params: dict[str, Any]) -> list[ReportRow]:
        return [
            ReportRow(key=key, label=label, values=[*buckets, sum(buckets, ZERO)])
            for key, (label, buckets) in sorted(data.items(), key=lambda kv: kv[1][0])
        ]

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        sums: list[Decimal | None] = [_sum(rows, i) for i in range(6)]
        return [ReportRow(key="total", label=_("Total"), kind="total", values=sums)]
