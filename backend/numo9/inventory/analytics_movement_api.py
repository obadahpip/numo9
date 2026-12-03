"""Stock-movement analysis API (H-10-T07), under ``/api/v1/o/<org>/inventory/analytics/``.

- ``movement`` — ``GET`` the movement & cover table: ``window`` (30 / 90 / 180 / 365; the
  organisation's default), ``as_at`` (default today, never in the future), ``exclude_stockouts``
  (``true`` / ``false``; the organisation's default), ``location`` (public id), ``class`` (``fast``
  / ``normal`` / ``slow`` / ``dead``), ``insufficient`` (``true``: only pairs with less history
  than the window), ``q`` (item code or name), ``sort`` (``SORTS``, default ``cover``),
  ``direction`` (``asc`` / ``desc``, default ``desc``) and ``limit`` (1–200, default 50) /
  ``offset``. Answers the period, the snapshot coverage, the thresholds, the count per class (of
  the rows matching everything but the class), the total and the page of rows — every figure of
  ``analytics_movement`` with the class and its reason (``cover_days`` null = no recent sales;
  ``sell_through`` / ``turnover`` / ``dio`` null = not defined) — and ``markdown_available``.
- ``movement/export`` — the same parameters + ``type=csv|xlsx``: every matching row (no paging).
- ``movement/write-downs`` — ``POST {items: [{item, location, qty?}], date?, reference?}``: one
  draft stock adjustment per location (``analytics_actions.create_write_downs``) — 201 with the
  drafts and their links; nothing is posted.
- ``movement/markdown`` — ``POST {items}``: a markdown price scenario through the installed
  provider; 409 ``inventory.analytics.markdown_unavailable`` until price scenarios (H-12) exist.

Features ``inventory.analytics.read`` (the table and export), ``inventory.items.write`` (the
write-down drafts: stock documents) and ``inventory.analytics.write`` (markdown) — 402 without
the Inventory product. Permissions ``inventory.analytics.view``, ``inventory.stock.manage``
(drafting adjustments) and ``inventory.analytics.manage``. Refusals ``{"code", "detail",
"field"}`` (400).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.items.models import Item
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import analytics_actions as actions
from .analytics_api import READ, WRITE, today
from .analytics_classes import CLASSES, Thresholds, apply, counts, idle_days, thresholds
from .analytics_export import CSV_TYPE, XLSX_TYPE, movement_csv, movement_xlsx
from .analytics_models import StockDailySnapshot
from .analytics_movement import WINDOWS, MovementQuery, MovementRow, analyse
from .api import WRITE as ITEMS_WRITE
from .api import money, num
from .models import InventoryError, Location
from .permissions import ANALYTICS_MANAGE, ANALYTICS_VIEW, STOCK_MANAGE
from .snapshots import state_of

SORTS = (
    "item", "location", "on_hand", "value", "velocity", "sigma", "cover", "last_sale",
    "last_receipt", "sell_through", "turnover", "dio", "class",
)  # fmt: skip
DEFAULT_SORT = "cover"
DEFAULT_LIMIT = 50
MAX_LIMIT = 200
CLASS_ORDER = {"dead": 0, "slow": 1, "normal": 2, "fast": 3}


def _refuse(field: str, message: str) -> InventoryError:
    return InventoryError.on(field, message, "inventory.analytics.parameter")


def _bool(params: Any, name: str, default: bool) -> bool:
    value = params.get(name)
    if value in (None, ""):
        return default
    if str(value).lower() in ("true", "1", "yes"):
        return True
    if str(value).lower() in ("false", "0", "no"):
        return False
    raise _refuse(name, _("Use true or false."))


def _int(params: Any, name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(params.get(name) or default)
    except ValueError:
        value = low - 1
    if not low <= value <= high:
        raise _refuse(
            name, _("Enter a number from %(low)s to %(high)s.") % {"low": low, "high": high}
        )
    return value


@dataclass
class MovementRequest:
    query: MovementQuery
    limits: Thresholds
    cls: str | None
    insufficient: bool
    text: str
    sort: str
    descending: bool
    limit: int
    offset: int


def parse(params: Any, organisation: Any) -> MovementRequest:
    limits = thresholds(organisation)
    now = today(organisation)
    as_at = now
    if params.get("as_at"):
        try:
            as_at = dt.date.fromisoformat(str(params["as_at"]))
        except ValueError:
            raise _refuse("as_at", _("Enter a date as YYYY-MM-DD.")) from None
        if as_at > now:
            raise _refuse("as_at", _("Choose today or an earlier date."))
    try:
        window = int(params.get("window") or limits.window)
    except ValueError:
        window = 0
    if window not in WINDOWS:
        raise _refuse("window", _("Choose 30, 90, 180 or 365 days."))
    location_id = None
    if params.get("location"):
        try:
            location_id = (
                Location._base_manager.filter(
                    organisation_id=organisation.pk, public_id=str(params["location"])
                )
                .values_list("pk", flat=True)
                .first()
            )
        except (ValueError, ValidationError):
            location_id = None
        if location_id is None:
            raise _refuse("location", _("Nothing found for location."))
    cls = params.get("class") or None
    if cls is not None and cls not in CLASSES:
        raise _refuse("class", _("Choose fast, normal, slow or dead."))
    sort = params.get("sort") or DEFAULT_SORT
    if sort not in SORTS:
        raise _refuse("sort", _("Choose one of: %(sorts)s.") % {"sorts": ", ".join(SORTS)})
    direction = params.get("direction") or "desc"
    if direction not in ("asc", "desc"):
        raise _refuse("direction", _("Choose asc or desc."))
    return MovementRequest(
        query=MovementQuery(
            as_at,
            window,
            exclude_stockouts=_bool(params, "exclude_stockouts", limits.exclude_stockouts),
            location_id=location_id,
        ),
        limits=limits,
        cls=cls,
        insufficient=_bool(params, "insufficient", False),
        text=str(params.get("q") or "").strip(),
        sort=sort,
        descending=direction == "desc",
        limit=_int(params, "limit", DEFAULT_LIMIT, 1, MAX_LIMIT),
        offset=_int(params, "offset", 0, 0, 10**6),
    )


# ---- rows --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Ref:
    public_id: str
    code: str
    name: str


@dataclass
class Shown:
    row: MovementRow
    item: Ref
    location: Ref


def _refs(model: Any, organisation: Any, ids: set[int]) -> dict[int, Ref]:
    """Public id, code and name by primary key — plain values (no model instances: the analysis
    reads up to every item × location of the organisation)."""
    return {
        pk: Ref(str(public_id), code, name)
        for pk, public_id, code, name in model._base_manager.filter(
            organisation_id=organisation.pk, pk__in=ids
        ).values_list("pk", "public_id", "code", "name")
    }


def _sort_value(shown: Shown, sort: str) -> Any:
    row = shown.row
    infinite = Decimal("1e12")
    values: dict[str, Any] = {
        "item": (shown.item.code, shown.location.code),
        "location": (shown.location.code, shown.item.code),
        "on_hand": row.on_hand,
        "value": row.on_hand_value,
        "velocity": row.velocity.velocity,
        "sigma": row.velocity.sigma,
        "cover": infinite if row.cover_days is None else row.cover_days,  # none = ∞
        "last_sale": row.last_sale,
        "last_receipt": row.last_receipt,
        "sell_through": row.sell_through,
        "turnover": row.turnover,
        "dio": row.dio,
        "class": CLASS_ORDER.get(row.cls, 9),
    }
    return values[sort]


def _ordered(rows: list[Shown], sort: str, descending: bool) -> list[Shown]:
    """Sorted by ``sort`` (ties: item code, location code); undefined values last either way."""
    rows = sorted(rows, key=lambda s: (s.item.code, s.location.code))
    known = [s for s in rows if _sort_value(s, sort) is not None]
    unknown = [s for s in rows if _sort_value(s, sort) is None]
    known.sort(key=lambda s: _sort_value(s, sort), reverse=descending)
    return known + unknown


def matching(organisation: Any, wanted: MovementRequest) -> tuple[list[Shown], dict[str, int]]:
    """Every row of the analysis that matches the request, sorted, and the counts per class (of
    the rows matching everything but the class)."""
    rows = apply(
        analyse(organisation, wanted.query), organisation, wanted.query.as_at, wanted.limits
    )
    items = _refs(Item, organisation, {r.item_id for r in rows})
    places = _refs(Location, organisation, {r.location_id for r in rows})
    shown = [Shown(r, items[r.item_id], places[r.location_id]) for r in rows]
    if wanted.text:
        text = wanted.text.lower()
        shown = [s for s in shown if text in s.item.code.lower() or text in s.item.name.lower()]
    if wanted.insufficient:
        shown = [s for s in shown if s.row.velocity.insufficient_history]
    found = counts(s.row for s in shown)
    found["all"] = len(shown)
    found["insufficient_history"] = sum(1 for s in shown if s.row.velocity.insufficient_history)
    if wanted.cls is not None:
        shown = [s for s in shown if s.row.cls == wanted.cls]
    return _ordered(shown, wanted.sort, wanted.descending), found


def _opt(value: Decimal | None, places: str = "") -> str | None:
    if value is None:
        return None
    return money(value) if places == "money" else f"{value}"


def row_body(shown: Shown, as_at: dt.date) -> dict[str, Any]:
    row, velocity = shown.row, shown.row.velocity
    return {
        "item": {"id": shown.item.public_id, "code": shown.item.code, "name": shown.item.name},
        "location": {
            "id": shown.location.public_id,
            "code": shown.location.code,
            "name": shown.location.name,
        },
        "on_hand": num(row.on_hand),
        "on_hand_value": money(row.on_hand_value),
        "back_order": row.back_order,
        "sold": num(row.sold),
        "velocity": f"{velocity.velocity}",
        "sigma": f"{velocity.sigma}",
        "days": velocity.days,
        "history_days": velocity.history_days,
        "stockout_days": velocity.stockout_days,
        "insufficient_history": velocity.insufficient_history,
        "cover_days": _opt(row.cover_days),
        "last_sale": row.last_sale.isoformat() if row.last_sale else None,
        "last_receipt": row.last_receipt.isoformat() if row.last_receipt else None,
        "idle_days": idle_days(row, as_at),
        "opening": num(row.opening),
        "received": num(row.received),
        "sell_through": _opt(row.sell_through),
        "cogs": money(row.cogs),
        "average_value": money(row.average_value),
        "turnover": _opt(row.turnover),
        "dio": _opt(row.dio),
        "class": row.cls,
        "reason": row.reason,
    }


def movement_body(organisation: Any, params: Any) -> dict[str, Any]:
    wanted = parse(params, organisation)
    rows, found = matching(organisation, wanted)
    page = rows[wanted.offset : wanted.offset + wanted.limit]
    query, limits = wanted.query, wanted.limits
    return {
        "as_at": query.as_at.isoformat(),
        "window": query.window,
        "exclude_stockouts": query.exclude_stockouts,
        "period": {"from": query.start.isoformat(), "to": query.as_at.isoformat()},
        "snapshot": state_of(organisation),
        "thresholds": {
            "dead_days": limits.dead_days,
            "slow_cover_days": limits.slow_cover_days,
            "fast_cover_days": limits.fast_cover_days,
        },
        "counts": found,
        "total": len(rows),
        "sort": wanted.sort,
        "direction": "desc" if wanted.descending else "asc",
        "limit": wanted.limit,
        "offset": wanted.offset,
        "markdown_available": bool(actions.markdown_provider().available),
        "rows": [row_body(s, query.as_at) for s in page],
    }


MOVEMENT_PARAMETERS = [
    OpenApiParameter("window", int, enum=list(WINDOWS)),
    OpenApiParameter("as_at", OpenApiTypes.DATE),
    OpenApiParameter("exclude_stockouts", bool),
    OpenApiParameter("location", OpenApiTypes.UUID),
    OpenApiParameter("class", str, enum=list(CLASSES)),
    OpenApiParameter("insufficient", bool),
    OpenApiParameter("q", str),
    OpenApiParameter("sort", str, enum=list(SORTS)),
    OpenApiParameter("direction", str, enum=["asc", "desc"]),
    OpenApiParameter("limit", int),
    OpenApiParameter("offset", int),
]


def _guard(action: Any) -> Any:
    try:
        return action()
    except InventoryError as error:
        return error.as_response()


class MovementView(APIView):
    queryset = StockDailySnapshot._base_manager.none()  # tenant sweep: snapshot rows

    @requires_permission(ANALYTICS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_analytics_movement",
        summary="Stock movement & cover per item and location: velocity, σ, cover, sell-through, "
        "turnover, DIO and class",
        parameters=MOVEMENT_PARAMETERS,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Any:
        return _guard(lambda: Response(movement_body(current_org(), request.query_params)))


class MovementExportView(APIView):
    queryset = StockDailySnapshot._base_manager.none()

    @requires_permission(ANALYTICS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_analytics_movement_export",
        summary="Every row of the movement & cover table, as CSV or XLSX",
        parameters=[*MOVEMENT_PARAMETERS, OpenApiParameter("type", str, enum=["csv", "xlsx"])],
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any) -> Any:
        def export() -> HttpResponse:
            organisation = current_org()
            kind = request.query_params.get("type") or "csv"
            if kind not in ("csv", "xlsx"):
                raise _refuse("type", _("Choose csv or xlsx."))
            wanted = parse(request.query_params, organisation)
            rows, _found = matching(organisation, wanted)
            bodies = [row_body(s, wanted.query.as_at) for s in rows]
            query = wanted.query
            stem = f"movement-{query.window}d-{query.as_at}"
            if kind == "csv":
                response = HttpResponse(movement_csv(bodies), content_type=CSV_TYPE)
            else:
                title = _("Movement & cover, %(days)s days to %(date)s") % {
                    "days": query.window,
                    "date": query.as_at.isoformat(),
                }
                response = HttpResponse(movement_xlsx(bodies, title), content_type=XLSX_TYPE)
            response["Content-Disposition"] = f'attachment; filename="{stem}.{kind}"'
            return response

        return _guard(export)


# ---- actions -----------------------------------------------------------------------------------


class PickSerializer(serializers.Serializer[Any]):
    item = serializers.UUIDField()
    location = serializers.UUIDField()
    qty = serializers.DecimalField(max_digits=18, decimal_places=4, required=False)


class WriteDownSerializer(serializers.Serializer[Any]):
    items = PickSerializer(many=True)
    date = serializers.DateField(required=False)
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True)


class MarkdownSerializer(serializers.Serializer[Any]):
    items = PickSerializer(many=True)


def picks(organisation: Any, rows: list[dict[str, Any]]) -> list[actions.Pick]:
    item_ids = dict(
        Item._base_manager.filter(
            organisation_id=organisation.pk, public_id__in={r["item"] for r in rows}
        ).values_list("public_id", "pk")
    )
    location_ids = dict(
        Location._base_manager.filter(
            organisation_id=organisation.pk, public_id__in={r["location"] for r in rows}
        ).values_list("public_id", "pk")
    )
    out = []
    for row in rows:
        if row["item"] not in item_ids or row["location"] not in location_ids:
            raise _refuse("items", _("Nothing found for one of the items."))
        out.append(
            actions.Pick(item_ids[row["item"]], location_ids[row["location"]], row.get("qty"))
        )
    return out


def drafts_body(organisation: Any, result: actions.WriteDownResult) -> dict[str, Any]:
    base = f"/o/{organisation.public_id}/inventory/adjustments"
    return {
        "drafts": [
            {
                "id": str(d.adjustment.public_id),
                "status": d.adjustment.status,
                "href": f"{base}/{d.adjustment.public_id}",
                "location": {"id": str(d.location.public_id), "code": d.location.code,
                             "name": d.location.name},
                "estimated_value": money(d.estimated_value),
                "lines": [
                    {"item": {"id": str(x.item.public_id), "code": x.item.code,
                              "name": x.item.name},
                     "qty": num(x.qty), "estimated_value": money(x.estimated_value)}
                    for x in d.lines
                ],
            }
            for d in result.drafts
        ],
        "skipped": len(result.skipped),
    }  # fmt: skip


class WriteDownView(APIView):
    queryset = StockDailySnapshot._base_manager.none()

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(ITEMS_WRITE)
    @extend_schema(
        operation_id="inventory_analytics_movement_write_downs",
        summary="Draft write-down stock adjustments (one per location) for slow or dead stock",
        request=WriteDownSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Any:
        given = WriteDownSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        organisation = current_org()

        def draft() -> Response:
            data = given.validated_data
            result = actions.create_write_downs(
                organisation,
                picks(organisation, data["items"]),
                date=data.get("date") or today(organisation),
                reference=data.get("reference", ""),
                user=request.user,
            )
            return Response(drafts_body(organisation, result), status=201)

        return _guard(draft)


class MarkdownView(APIView):
    queryset = StockDailySnapshot._base_manager.none()

    @requires_permission(ANALYTICS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_analytics_movement_markdown",
        summary="Start a markdown price scenario for slow or dead stock (with price scenarios)",
        request=MarkdownSerializer,
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Any:
        given = MarkdownSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        organisation = current_org()

        def start() -> Response:
            chosen = picks(organisation, given.validated_data["items"])
            return Response(actions.create_markdown(organisation, chosen, request.user), 201)

        return _guard(start)
