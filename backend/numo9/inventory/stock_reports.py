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

from django.db.models import Sum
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
class InventoryValuationReport(ReportDefinition):
    id = "inventory_valuation"
    slug = "inventory-valuation"
    name = gettext_lazy("Inventory valuation")
    description = gettext_lazy(
        "Stock quantity and value as at a date by item, category or location, tied to the GL."
    )
    category = CATEGORY
    feature = FEATURE
    permission = PERMISSION
    keywords = (gettext_lazy("stock valuation"), gettext_lazy("inventory value"))
    params = (
        ParamSpec("as_of", "date"),
        ParamSpec("group_by", "choice", "item", GROUPS),
        ParamSpec("location", "text"),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column("quantity", _("Quantity")),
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
