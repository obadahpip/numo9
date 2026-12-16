"""Inventory analytics APIs (H-09), under ``/api/v1/o/<org>/inventory/analytics/``.

- ``rankings`` — ``GET`` the best sellers (H-09-T08): ``metric`` (``qty`` / ``revenue`` /
  ``margin`` / ``margin_pct``, default revenue), the period (``preset``: ``this_month``,
  ``last_month``, ``this_quarter`` — the default —, ``last_quarter``, ``ytd`` (fiscal year to
  date), ``last_90_days``, ``last_12_months``; or ``from`` + ``to``), filters ``category``,
  ``location``, ``customer``, ``price_list`` (public ids) and ``item_type``, ``direction``
  ``top`` / ``bottom`` and ``limit`` (1–50, default 10). Answers the period and the comparison
  period, ``as_of`` (the freshness stamp), the totals of every ranked item, the ABC thresholds and
  summary, and the rows: rank, previous rank, movement, the item, quantity, revenue, COGS, margin,
  margin % (null = n/a), the metric's value and the ABC class. ``trend=1`` adds each row's
  ``trend``: quantity, revenue and margin per month over the 12 months ending with the period
  (the item's Analytics tab figures — the mobile sparkline, Y-02-T40).
- ``rankings/export`` — ``GET`` the same parameters + ``type=csv|xlsx`` (``format`` is DRF's
  renderer switch): the fact lines behind the rows shown (EXTRA X11) — their sums per item equal
  the rows, so the export sums to the widget.
- ``rankings/lines`` — ``GET`` the same parameters + ``item``: the lines behind one item's figures
  (the drill-down; their total = the figure).
- ``settings`` — ``GET`` / ``PUT`` ``{abc_a, abc_b}``: the ABC thresholds (H-09-T07); H-10 adds
  ``dead_days``, ``slow_cover_days``, ``fast_cover_days``, ``window`` and ``exclude_stockouts``
  (a ``PUT`` may send either group; audited).
- ``freshness`` / ``refresh`` — H-09-T05.
- ``…/inventory/items/<id>/analytics`` — ``GET`` the item's Analytics tab (H-09-T10): its rank by
  revenue, quantity and margin over the last 90 days with movement and ABC class, and its revenue,
  quantity and margin per month over the last 12 months.

Feature ``inventory.analytics.read`` (``.write`` for the thresholds) — without the Inventory
product the answer is 402. Permissions ``inventory.analytics.view`` (``.manage`` for the
thresholds). Refusals answer ``{"code", "detail", "field"}`` (400).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.items.models import Item
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .analytics_abc import apply, set_thresholds, settings_for, summary, thresholds
from .analytics_export import CSV_TYPE, XLSX_TYPE, fact_lines, to_csv, to_xlsx
from .analytics_models import AnalyticsSettings, SalesFactState, SalesItemFact
from .analytics_rankings import (
    COSTED_TYPE,
    ITEM_TYPES,
    METRICS,
    RankingError,
    RankingQuery,
    RankRow,
    rankings,
)
from .analytics_refresh import freshness, refresh
from .api import money, num
from .models import InventoryError
from .permissions import ANALYTICS_MANAGE, ANALYTICS_VIEW

READ = "inventory.analytics.read"
WRITE = "inventory.analytics.write"
PRESETS = (
    "this_month",
    "last_month",
    "this_quarter",
    "last_quarter",
    "ytd",
    "last_90_days",
    "last_12_months",
)
DEFAULT_PRESET = "this_quarter"
DEFAULT_LIMIT = 10
MAX_LIMIT = 50
ITEM_WINDOW_DAYS = 90


# ---- parameters --------------------------------------------------------------------------------


def _refuse(
    field: str, message: str, code: str = "inventory.analytics.parameter"
) -> InventoryError:
    return InventoryError.on(field, message, code)


def today(organisation: Any) -> dt.date:
    from numo9.contacts.models import organisation_today

    return organisation_today(organisation)


def _month_start(day: dt.date, back: int = 0) -> dt.date:
    index = day.year * 12 + day.month - 1 - back
    return dt.date(index // 12, index % 12 + 1, 1)


def preset_period(organisation: Any, preset: str, day: dt.date) -> tuple[dt.date, dt.date]:
    """The dates of a period preset on the organisation's ``day``."""
    if preset == "this_month":
        return _month_start(day), day
    if preset == "last_month":
        start = _month_start(day, 1)
        return start, _month_start(day) - dt.timedelta(days=1)
    quarter = _month_start(day, (day.month - 1) % 3)
    if preset == "this_quarter":
        return quarter, day
    if preset == "last_quarter":
        return _month_start(quarter, 3), quarter - dt.timedelta(days=1)
    if preset == "ytd":
        from .costing_settings import fiscal_year_start

        return fiscal_year_start(organisation, day), day
    if preset == "last_90_days":
        return day - dt.timedelta(days=ITEM_WINDOW_DAYS - 1), day
    if preset == "last_12_months":
        return _month_start(day, 11), day
    raise _refuse("preset", _("Choose one of: %(presets)s.") % {"presets": ", ".join(PRESETS)})


def _date(params: Any, name: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(params.get(name)))
    except ValueError:
        raise _refuse(name, _("Enter a date as YYYY-MM-DD.")) from None


def _ref(model: Any, params: Any, name: str, organisation: Any) -> int | None:
    value = params.get(name)
    if not value:
        return None
    try:
        found = model._base_manager.filter(
            organisation_id=organisation.pk, public_id=str(value)
        ).values_list("pk", flat=True)
        pk = found.first()
    except (ValueError, ValidationError):  # a value that isn't a uuid
        pk = None
    if pk is None:
        raise _refuse(name, _("Nothing found for %(name)s.") % {"name": name})
    return int(pk)


def parse_query(params: Any, organisation: Any) -> tuple[RankingQuery, str]:
    """The ranking query of the request's parameters, and the preset (or "custom")."""
    from numo9.contacts.models import Contact
    from numo9.items.models import ItemCategory, PriceList

    from .models import Location

    if params.get("from") or params.get("to"):
        date_from, date_to, preset = _date(params, "from"), _date(params, "to"), "custom"
    else:
        preset = params.get("preset") or DEFAULT_PRESET
        date_from, date_to = preset_period(organisation, preset, today(organisation))
    item_type = params.get("item_type") or None
    if item_type is not None and item_type not in ITEM_TYPES:
        raise _refuse(
            "item_type", _("Choose one of: %(types)s.") % {"types": ", ".join(ITEM_TYPES)}
        )
    metric = params.get("metric") or "revenue"
    if metric not in METRICS:
        raise _refuse("metric", _("Choose one of: %(metrics)s.") % {"metrics": ", ".join(METRICS)})
    try:
        query = RankingQuery(
            date_from,
            date_to,
            metric=metric,
            category_id=_ref(ItemCategory, params, "category", organisation),
            location_id=_ref(Location, params, "location", organisation),
            customer_id=_ref(Contact, params, "customer", organisation),
            price_list_id=_ref(PriceList, params, "price_list", organisation),
            item_type=item_type,
        )
    except RankingError as error:
        field = {"date_to": "to", "date_from": "from"}.get(error.field, error.field)
        raise _refuse(field, _("The period ends before it starts.")) from None
    return query, preset


def _view(params: Any) -> tuple[str, int]:
    direction = params.get("direction") or "top"
    if direction not in ("top", "bottom"):
        raise _refuse("direction", _("Choose top or bottom."))
    try:
        limit = int(params.get("limit") or DEFAULT_LIMIT)
    except ValueError:
        limit = 0
    if not 1 <= limit <= MAX_LIMIT:
        raise _refuse("limit", _("Show between 1 and %(max)s items.") % {"max": MAX_LIMIT})
    return direction, limit


# ---- bodies ------------------------------------------------------------------------------------


def _opt(value: Decimal | None) -> str | None:
    return money(value) if value is not None else None


def row_body(row: RankRow, metric: str) -> dict[str, Any]:
    value = row.value(metric)
    return {
        "rank": row.rank,
        "previous_rank": row.previous_rank,
        "movement": row.movement,
        "item": {
            "id": None,  # filled by the caller (public ids are read in one query)
            "code": row.code,
            "name": row.name,
            "type": row.item_type,
        },
        "qty": num(row.qty),
        "revenue": money(row.revenue),
        "cogs": _opt(row.cogs),
        "margin": _opt(row.margin),
        "margin_pct": f"{row.margin_pct:.1f}" if row.margin_pct is not None else None,
        "value": None if value is None else (num(value) if metric == "qty" else f"{value:.2f}"),
        "abc": row.abc,
    }


def _public_ids(item_ids: list[int]) -> dict[int, str]:
    from numo9.items.models import Item

    return {
        pk: str(public_id)
        for pk, public_id in Item._base_manager.filter(pk__in=item_ids).values_list(
            "pk", "public_id"
        )
    }


def monthly_trends(
    organisation: Any, shown: list[RankRow], end: dt.date
) -> dict[int, list[dict[str, Any]]]:
    """Y-02-T40 (``?trend=1``): each shown item's quantity, revenue and margin per month over the
    12 months ending with the period's last month — the figures of the item's Analytics tab
    (H-09-T10, same facts, unfiltered), in one query for every row. Margin is null for an item
    without cost (not a tracked item)."""
    first = _month_start(end, 11)
    found: dict[tuple[int, dt.date], dict[str, Any]] = {}
    facts: Any = (
        SalesItemFact._base_manager.filter(
            organisation_id=organisation.pk,
            item_id__in=[r.item_id for r in shown],
            date__gte=first,
            date__lte=end,
        )
        .annotate(month=TruncMonth("date"))
        .values("item_id", "month")
        .annotate(qty=Sum("qty_base"), revenue=Sum("revenue_base"), cogs=Sum("cogs_base"))
    )
    for row in facts:
        month = row["month"].date() if isinstance(row["month"], dt.datetime) else row["month"]
        found[(row["item_id"], month)] = row
    trends: dict[int, list[dict[str, Any]]] = {}
    for item in shown:
        costed = item.item_type == COSTED_TYPE
        points = []
        for back in range(11, -1, -1):
            month = _month_start(end, back)
            fact = found.get((item.item_id, month))
            revenue = Decimal(fact["revenue"]) if fact else Decimal(0)
            cogs = Decimal(fact["cogs"]) if fact else Decimal(0)
            points.append(
                {
                    "month": month.strftime("%Y-%m"),
                    "qty": num(fact["qty"] if fact else 0),
                    "revenue": money(revenue),
                    "margin": money(revenue - cogs) if costed else None,
                }
            )
        trends[item.item_id] = points
    return trends


def ranking_body(organisation: Any, params: Any) -> tuple[dict[str, Any], list[RankRow]]:
    query, preset = parse_query(params, organisation)
    direction, limit = _view(params)
    result = rankings(organisation, query)
    ranked = apply(result, organisation)
    shown = ranked[:limit] if direction == "top" else list(reversed(ranked[-limit:]))
    ids = _public_ids([r.item_id for r in shown])
    trends = (
        monthly_trends(organisation, shown, query.date_to)
        if str(params.get("trend") or "").lower() in ("1", "true")
        else None
    )
    rows = []
    for row in shown:
        body = row_body(row, query.metric)
        body["item"]["id"] = ids.get(row.item_id)
        if trends is not None:
            body["trend"] = trends[row.item_id]
        rows.append(body)
    a, b = thresholds(organisation)
    previous = query.previous
    totals = result.totals
    return (
        {
            "metric": query.metric,
            "preset": preset,
            "period": {"from": query.date_from.isoformat(), "to": query.date_to.isoformat()},
            "previous": {"from": previous[0].isoformat(), "to": previous[1].isoformat()},
            "direction": direction,
            "limit": limit,
            **freshness(organisation),
            "totals": {
                "items": totals.get("items", 0),
                "qty": num(totals.get("qty", 0)),
                "revenue": money(totals.get("revenue", 0)),
                "cogs": money(totals.get("cogs", 0)),
            },
            "abc": {
                "thresholds": {"a": f"{a:.2f}", "b": f"{b:.2f}", "c": f"{100 - a - b:.2f}"},
                "summary": {
                    letter: {
                        "items": part["items"],
                        "revenue": money(part["revenue"]),
                        "share": f"{part['share']:.1f}",
                    }
                    for letter, part in summary(ranked).items()
                },
            },
            "rows": rows,
        },
        shown,
    )


def _line_body(line: dict[str, Any]) -> dict[str, Any]:
    return {
        **line,
        "date": line["date"].isoformat(),
        "qty": num(line["qty"]),
        "revenue": money(line["revenue"]),
        "cogs": _opt(line["cogs"]),
        "margin": _opt(line["margin"]),
    }


RANKING_PARAMETERS = [
    OpenApiParameter("metric", str, enum=list(METRICS)),
    OpenApiParameter("preset", str, enum=list(PRESETS)),
    OpenApiParameter("from", OpenApiTypes.DATE),
    OpenApiParameter("to", OpenApiTypes.DATE),
    OpenApiParameter("category", OpenApiTypes.UUID),
    OpenApiParameter("location", OpenApiTypes.UUID),
    OpenApiParameter("customer", OpenApiTypes.UUID),
    OpenApiParameter("price_list", OpenApiTypes.UUID),
    OpenApiParameter("item_type", str, enum=list(ITEM_TYPES)),
    OpenApiParameter("direction", str, enum=["top", "bottom"]),
    OpenApiParameter("limit", int),
]


def _guard(action: Any) -> Any:
    try:
        return action()
    except InventoryError as error:
        return error.as_response()


# ---- views -------------------------------------------------------------------------------------


class RankingsView(APIView):
    queryset = SalesItemFact._base_manager.none()  # tenant sweep: no row of its own

    @requires_permission(ANALYTICS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_analytics_rankings",
        summary="Best-selling items by quantity, revenue or margin, with movement and ABC",
        parameters=[*RANKING_PARAMETERS, OpenApiParameter("trend", OpenApiTypes.BOOL)],
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return _guard(lambda: Response(ranking_body(current_org(), request.query_params)[0]))  # type: ignore[no-any-return]


class RankingsExportView(APIView):
    queryset = SalesItemFact._base_manager.none()

    @requires_permission(ANALYTICS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_analytics_rankings_export",
        summary="The lines behind the ranking shown, as CSV or XLSX",
        parameters=[*RANKING_PARAMETERS, OpenApiParameter("type", str, enum=["csv", "xlsx"])],
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any) -> Any:
        def export() -> HttpResponse:
            organisation = current_org()
            kind = request.query_params.get("type") or "csv"
            if kind not in ("csv", "xlsx"):
                raise _refuse("type", _("Choose csv or xlsx."))
            body, shown = ranking_body(organisation, request.query_params)
            query, _preset = parse_query(request.query_params, organisation)
            lines = fact_lines(organisation, query, [r.item_id for r in shown])
            stem = f"best-sellers-{query.metric}-{query.date_from}-{query.date_to}"
            if kind == "csv":
                response = HttpResponse(to_csv(lines), content_type=CSV_TYPE)
            else:
                title = _("Best sellers %(from)s – %(to)s") % {
                    "from": body["period"]["from"],
                    "to": body["period"]["to"],
                }
                response = HttpResponse(to_xlsx(lines, title), content_type=XLSX_TYPE)
            response["Content-Disposition"] = f'attachment; filename="{stem}.{kind}"'
            return response

        return _guard(export)


class RankingLinesView(APIView):
    queryset = SalesItemFact._base_manager.none()

    @requires_permission(ANALYTICS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_analytics_ranking_lines",
        summary="The invoice and credit-note lines behind one item's figures",
        parameters=[*RANKING_PARAMETERS, OpenApiParameter("item", OpenApiTypes.UUID)],
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Any:
        def lines() -> Response:
            organisation = current_org()
            query, _preset = parse_query(request.query_params, organisation)
            item = _ref(Item, request.query_params, "item", organisation)
            if item is None:
                raise _refuse("item", _("Choose an item."))
            found = fact_lines(organisation, query, [item])
            totals = {
                "qty": num(sum((x["qty"] for x in found), Decimal(0))),
                "revenue": money(sum((x["revenue"] for x in found), Decimal(0))),
            }
            return Response(
                {
                    "period": {
                        "from": query.date_from.isoformat(),
                        "to": query.date_to.isoformat(),
                    },
                    "count": len(found),
                    "totals": totals,
                    "lines": [_line_body(x) for x in found],
                }
            )

        return _guard(lines)


class ThresholdsSerializer(serializers.Serializer[Any]):
    """ABC thresholds (H-09) and, optionally, the movement thresholds and defaults (H-10-T09);
    either group may be sent alone (both ABC values together)."""

    abc_a = serializers.DecimalField(max_digits=5, decimal_places=2, required=False)
    abc_b = serializers.DecimalField(max_digits=5, decimal_places=2, required=False)
    dead_days = serializers.IntegerField(required=False)
    slow_cover_days = serializers.IntegerField(required=False)
    fast_cover_days = serializers.IntegerField(required=False)
    window = serializers.IntegerField(required=False)
    exclude_stockouts = serializers.BooleanField(required=False)


MOVEMENT_FIELDS = ("dead_days", "slow_cover_days", "fast_cover_days", "window", "exclude_stockouts")


def _settings_body(organisation: Any) -> dict[str, Any]:
    from .analytics_classes import thresholds as movement_thresholds

    a, b = thresholds(organisation)
    limits = movement_thresholds(organisation)
    row = settings_for(organisation)
    return {
        # The settings row's public id (its audit history, H-10-T09); None until the first change.
        "id": None if row._state.adding else str(row.public_id),
        "abc_a": f"{a:.2f}",
        "abc_b": f"{b:.2f}",
        "abc_c": f"{100 - a - b:.2f}",
        "dead_days": limits.dead_days,
        "slow_cover_days": limits.slow_cover_days,
        "fast_cover_days": limits.fast_cover_days,
        "window": limits.window,
        "exclude_stockouts": limits.exclude_stockouts,
    }


def change_settings(organisation: Any, data: dict[str, Any], user: Any) -> None:
    """Apply the groups present in ``data`` in one transaction (one audited save each)."""
    from dataclasses import replace

    from django.db import transaction

    from .analytics_classes import set_thresholds as set_movement
    from .analytics_classes import thresholds as movement_thresholds

    has_abc = "abc_a" in data or "abc_b" in data
    moving = {k: data[k] for k in MOVEMENT_FIELDS if k in data}
    if not has_abc and not moving:
        raise _refuse("abc_a", _("Send the thresholds to change."))
    with transaction.atomic():
        if has_abc:
            if "abc_a" not in data or "abc_b" not in data:
                raise _refuse(
                    "abc_b" if "abc_a" in data else "abc_a",
                    _("Send both ABC thresholds."),
                )
            set_thresholds(organisation, data["abc_a"], data["abc_b"], user)
        if moving:
            set_movement(organisation, replace(movement_thresholds(organisation), **moving), user)


class AnalyticsSettingsView(APIView):
    queryset = AnalyticsSettings._base_manager.none()

    @requires_permission(ANALYTICS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_analytics_settings_get",
        summary="The ABC thresholds and the movement-class thresholds and defaults",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(_settings_body(current_org()))

    @requires_permission(ANALYTICS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_analytics_settings_put",
        summary="Change the ABC thresholds and / or the movement thresholds and defaults",
        request=ThresholdsSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Any:
        given = ThresholdsSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        organisation = current_org()

        def change() -> Response:
            change_settings(organisation, dict(given.validated_data), request.user)
            return Response(_settings_body(organisation))

        return _guard(change)


class AnalyticsFreshnessView(APIView):
    queryset = SalesFactState._base_manager.none()  # tenant sweep: rows of SalesFactState

    @requires_permission(ANALYTICS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_analytics_freshness",
        summary="When the inventory analytics were last rebuilt and updated",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(freshness(current_org()))


class AnalyticsRefreshView(APIView):
    queryset = SalesFactState._base_manager.none()

    @requires_permission(ANALYTICS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_analytics_refresh",
        summary="Rebuild the inventory analytics now (or in the background for big organisations)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 202: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        body = refresh(current_org(), request.user)
        return Response(body, status=200 if body["status"] == "done" else 202)


# ---- the item's Analytics tab (H-09-T10) -------------------------------------------------------


def item_analytics(organisation: Any, item: Any) -> dict[str, Any]:
    day = today(organisation)
    start = day - dt.timedelta(days=ITEM_WINDOW_DAYS - 1)
    ranks: dict[str, Any] = {}
    abc = ""
    for metric in ("revenue", "qty", "margin"):
        result = rankings(organisation, RankingQuery(start, day, metric=metric))
        mine = next((r for r in result.rows if r.item_id == item.pk), None)
        if metric == "revenue":
            classes = {r.item_id: r.abc for r in apply(result, organisation)}
            abc = classes.get(item.pk, "")
        ranks[metric] = {
            "rank": mine.rank if mine else None,
            "of": len(result.rows),
            "movement": mine.movement if mine else None,
            "previous_rank": mine.previous_rank if mine else None,
            "value": (
                None
                if mine is None or mine.value(metric) is None
                else num(mine.qty)
                if metric == "qty"
                else money(mine.value(metric))
            ),
        }
    first = _month_start(day, 11)
    monthly = {
        row["month"].date() if isinstance(row["month"], dt.datetime) else row["month"]: row
        for row in SalesItemFact._base_manager.filter(
            organisation_id=organisation.pk, item_id=item.pk, date__gte=first, date__lte=day
        )
        .annotate(month=TruncMonth("date"))
        .values("month")
        .annotate(qty=Sum("qty_base"), revenue=Sum("revenue_base"), cogs=Sum("cogs_base"))
        .order_by("month")
    }
    costed = item.type == COSTED_TYPE
    trend = []
    for back in range(11, -1, -1):
        month = _month_start(day, back)
        row = monthly.get(month)
        revenue = Decimal(row["revenue"]) if row else Decimal(0)
        cogs = Decimal(row["cogs"]) if row else Decimal(0)
        trend.append(
            {
                "month": month.strftime("%Y-%m"),
                "qty": num(row["qty"] if row else 0),
                "revenue": money(revenue),
                "margin": money(revenue - cogs) if costed else None,
            }
        )
    return {
        "item": {"id": str(item.public_id), "code": item.code, "name": item.name},
        "period": {"from": start.isoformat(), "to": day.isoformat()},
        "has_cost": costed,
        "abc": abc,
        "ranks": ranks,
        "trend": trend,
        **freshness(organisation),
    }


class ItemAnalyticsView(APIView):
    queryset = Item._base_manager.none()  # tenant sweep: the item of the URL

    @requires_permission(ANALYTICS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_item_analytics",
        summary="An item's ranks (last 90 days) and its monthly trend (last 12 months)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        item = Item.objects.filter(public_id=public_id).first()
        if item is None:
            raise NotFound()
        return Response(item_analytics(current_org(), item))
