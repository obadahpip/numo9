"""Batch and serial number APIs (H-06-T10), under ``/api/v1/o/<org>/inventory/``:

- ``batches`` — ``GET`` the batches: ``?item=``, ``?location=`` (batches with stock there),
  ``?q=`` (batch number, item code / SKU), ``?state=`` ``expired`` / ``soon`` (the chips),
  ``?in_stock=1`` (only batches with stock), ``limit`` / ``offset``; each with its dates, expiry
  state, quantity per location and on hand. ``batches/<id>`` — one batch;
  ``batches/<id>/trace`` — where it came from and where it went (``numo9.inventory.trace``).
- ``batches/suggest`` — ``GET ?item=&location=&qty=&date=`` the first-expiry-first-out
  suggestion (``numo9.inventory.fefo``): rows (batch, available, take, expiry state), expired
  batches skipped (listed apart), the shortfall and the organisation's expired-batch policy.
- ``serials`` — ``GET`` the serial numbers: ``?item=``, ``?status=`` (in_stock / issued /
  scrapped), ``?location=``, ``?q=``, ``limit`` / ``offset``. ``serials/<id>`` and
  ``serials/<id>/trace``.
- ``tracking-settings`` — ``GET`` / ``PUT {expired_policy, expiry_alert_days}`` (warn / block,
  0–365 days; audited).
- ``line-tracking`` — the batches / serials chosen for a line of a document another module moves
  stock for (goods receipt PO line, bill line, invoice line, credit-note line):
  ``GET ?source_type=&source_line=``, ``PUT {source_type, source_line, tracking}``,
  ``DELETE ?source_type=&source_line=``; used once when the movement is recorded.

Permissions: ``inventory.stock.view`` to read; ``inventory.stock.manage`` to choose line tracking;
``inventory.stock.post`` to change the settings. Features ``inventory.items.read`` / ``.write``.
Refusals ``{code, detail}`` (400).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q, QuerySet, Sum
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.items.models import Item
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import sources
from .api import READ, WRITE, location_ref, num, one_location, parse_date
from .documents_api import guarded
from .fefo import suggest, tracking_settings
from .models import (
    EXPIRY_SOON_DAYS,
    Batch,
    ExpiredPolicy,
    InventoryError,
    LineTracking,
    SerialNumber,
    SerialStatus,
    TrackingSettings,
)
from .permissions import STOCK_MANAGE, STOCK_POST, STOCK_VIEW
from .trace import batch_body, batch_trace, serial_body, serial_trace
from .tracking import Tracking

MAX_LIMIT, DEFAULT_LIMIT = 500, 100
#: Documents whose lines can carry tracking chosen ahead (their movements are recorded by hooks).
LINE_SOURCES = (sources.GOODS_RECEIPT, sources.BILL, sources.INVOICE_REVISION, sources.CREDIT_NOTE)


def _today() -> dt.date:
    from numo9.orgsettings.locks import local_date

    org = current_org()
    assert org is not None  # noqa: S101 — org-scoped route
    return local_date(org, dt.datetime.now(dt.UTC))


def _int(raw: Any, default: int, low: int, high: int) -> int:
    try:
        value = int(raw) if raw not in (None, "") else default
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


def _item(ref: Any, field: str = "item") -> Item:
    try:
        found: Item | None = Item.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    except (ValueError, DjangoValidationError):
        found = None
    if found is None:
        raise ValidationError({field: [_("This item doesn't exist.")]})
    return found


def _location(ref: Any) -> Any:
    try:
        return one_location(ref)
    except (ValueError, DjangoValidationError):  # not a uuid
        raise ValidationError({"location": [_("This location doesn't exist.")]}) from None


def _page(rows: QuerySet[Any], request: Request) -> tuple[list[Any], int]:
    limit = _int(request.query_params.get("limit"), DEFAULT_LIMIT, 1, MAX_LIMIT)
    offset = _int(request.query_params.get("offset"), 0, 0, 10**9)
    return list(rows[offset : offset + limit]), rows.count()


PAGE = [
    OpenApiParameter("limit", OpenApiTypes.INT, description="1–500 (100)"),
    OpenApiParameter("offset", OpenApiTypes.INT),
]


# ---- batches -------------------------------------------------------------------------------------


class BatchListView(APIView):
    queryset = Batch._base_manager.none()  # tenant sweep: rows of Batch

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_batches_list",
        summary="Batches with dates, expiry state and quantity per location",
        parameters=[
            OpenApiParameter("item", OpenApiTypes.UUID),
            OpenApiParameter("location", OpenApiTypes.UUID),
            OpenApiParameter("q", OpenApiTypes.STR),
            OpenApiParameter("state", OpenApiTypes.STR, description="expired | soon"),
            OpenApiParameter("in_stock", OpenApiTypes.BOOL),
            *PAGE,
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        today = _today()
        rows = Batch.objects.select_related("item__base_unit").annotate(held=Sum("levels__qty"))
        if params.get("item"):
            rows = rows.filter(item=_item(params["item"]))
        if params.get("location"):
            rows = rows.filter(
                levels__location=_location(params["location"]), levels__qty__gt=0
            ).distinct()
        if params.get("q"):
            text = params["q"].strip()
            rows = rows.filter(
                Q(number__icontains=text) | Q(item__code__iexact=text) | Q(item__sku__iexact=text)
            )
        state = params.get("state")
        if state == "expired":
            rows = rows.filter(expiry_date__lt=today)
        elif state == "soon":
            rows = rows.filter(
                expiry_date__gte=today, expiry_date__lte=today + dt.timedelta(EXPIRY_SOON_DAYS)
            )
        if params.get("in_stock") in ("1", "true"):
            rows = rows.filter(held__gt=0)
        page, count = _page(rows.order_by("item__code", "expiry_date", "number", "pk"), request)
        return Response({"count": count, "results": [batch_body(b, today) for b in page]})


def _one_batch(public_id: Any) -> Batch:
    found: Batch | None = (
        Batch.objects.select_related("item__base_unit").filter(public_id=public_id).first()
    )
    if found is None:
        raise NotFound(_("This batch doesn't exist."))
    return found


class BatchDetailView(APIView):
    queryset = Batch._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_batches_get",
        summary="One batch",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(batch_body(_one_batch(public_id), _today()))


class BatchTraceView(APIView):
    queryset = Batch._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_batches_trace",
        summary="Where a batch came from (receipts, suppliers) and where it went (customers)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(batch_trace(_one_batch(public_id), _today()))


class BatchSuggestView(APIView):
    queryset = Batch._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_batches_suggest",
        summary="First-expiry-first-out batches for a quantity at a location",
        parameters=[
            OpenApiParameter("item", OpenApiTypes.UUID, required=True),
            OpenApiParameter("location", OpenApiTypes.UUID, required=True),
            OpenApiParameter("qty", OpenApiTypes.STR, required=True),
            OpenApiParameter("date", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        item = _item(params.get("item"))
        where = _location(params.get("location"))
        try:
            qty = Decimal(str(params.get("qty", "")).strip())
        except (InvalidOperation, ValueError):
            raise ValidationError({"qty": [_("Enter a quantity above zero.")]}) from None
        if not qty.is_finite() or qty <= 0:
            raise ValidationError({"qty": [_("Enter a quantity above zero.")]})
        day = parse_date(params.get("date"), "date") or _today()
        found = suggest(item, where, qty, day)

        def row(s: Any) -> dict[str, Any]:
            return {
                "batch": {
                    "id": str(s.batch.public_id),
                    "number": s.batch.number,
                    "mfg_date": s.batch.mfg_date.isoformat() if s.batch.mfg_date else None,
                    "expiry_date": s.batch.expiry_date.isoformat() if s.batch.expiry_date else None,
                },
                "available": num(s.available),
                "take": num(s.take),
                "expiry_state": s.expiry_state,
            }

        return Response(
            {
                "item": str(item.public_id),
                "location": location_ref(where),
                "qty": num(qty),
                "date": day.isoformat(),
                "rows": [row(s) for s in found.rows],
                "expired": [row(s) for s in found.expired],
                "shortfall": num(found.shortfall),
                "expired_policy": tracking_settings(item.organisation).expired_policy,
            }
        )


# ---- serials -------------------------------------------------------------------------------------


def _serial_row(serial: SerialNumber) -> dict[str, Any]:
    body = serial_body(serial)
    last = serial.last_movement
    body["last_movement"] = (
        {"id": str(last.public_id), "date": last.date.isoformat(), "type": last.type}
        if last is not None
        else None
    )
    return body


class SerialListView(APIView):
    queryset = SerialNumber._base_manager.none()  # tenant sweep: rows of SerialNumber

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_serials_list",
        summary="Serial numbers with status and location",
        parameters=[
            OpenApiParameter("item", OpenApiTypes.UUID),
            OpenApiParameter(
                "status", OpenApiTypes.STR, description="in_stock | issued | scrapped"
            ),
            OpenApiParameter("location", OpenApiTypes.UUID),
            OpenApiParameter("q", OpenApiTypes.STR),
            *PAGE,
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        rows = SerialNumber.objects.select_related("item__base_unit", "location", "last_movement")
        if params.get("item"):
            rows = rows.filter(item=_item(params["item"]))
        if params.get("status"):
            if params["status"] not in SerialStatus.values:
                raise ValidationError({"status": [_("Choose in_stock, issued or scrapped.")]})
            rows = rows.filter(status=params["status"])
        if params.get("location"):
            rows = rows.filter(location=_location(params["location"]))
        if params.get("q"):
            text = params["q"].strip()
            rows = rows.filter(
                Q(number__icontains=text) | Q(item__code__iexact=text) | Q(item__sku__iexact=text)
            )
        page, count = _page(rows.order_by("item__code", "number", "pk"), request)
        return Response({"count": count, "results": [_serial_row(s) for s in page]})


def _one_serial(public_id: Any) -> SerialNumber:
    found: SerialNumber | None = (
        SerialNumber.objects.select_related("item__base_unit", "location", "last_movement")
        .filter(public_id=public_id)
        .first()
    )
    if found is None:
        raise NotFound(_("This serial number doesn't exist."))
    return found


class SerialDetailView(APIView):
    queryset = SerialNumber._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_serials_get",
        summary="One serial number",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(_serial_row(_one_serial(public_id)))


class SerialTraceView(APIView):
    queryset = SerialNumber._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_serials_trace",
        summary="Where a serial number came from (receipt, supplier) and every movement since",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(serial_trace(_one_serial(public_id)))


# ---- settings ------------------------------------------------------------------------------------


def _settings_body(found: TrackingSettings) -> dict[str, Any]:
    return {
        "expired_policy": found.expired_policy,
        "expiry_alert_days": found.expiry_alert_days,
        "soon_days": EXPIRY_SOON_DAYS,
    }


class TrackingSettingsSerializer(serializers.Serializer[Any]):
    expired_policy = serializers.ChoiceField(choices=ExpiredPolicy.values, required=False)
    expiry_alert_days = serializers.IntegerField(min_value=0, max_value=365, required=False)


class TrackingSettingsView(APIView):
    queryset = TrackingSettings._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_tracking_settings_get",
        summary="Batch settings: expired-batch policy and expiry alert days",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(_settings_body(tracking_settings(current_org())))

    @requires_permission(STOCK_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_tracking_settings_put",
        summary="Change the batch settings (audited)",
        request=TrackingSettingsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        given = TrackingSettingsSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        found = tracking_settings(current_org())
        for field, value in given.validated_data.items():
            setattr(found, field, value)
        found.save()
        return Response(_settings_body(found))


# ---- line tracking -------------------------------------------------------------------------------


class LineTrackingSerializer(serializers.Serializer[Any]):
    source_type = serializers.ChoiceField(choices=LINE_SOURCES)
    source_line = serializers.UUIDField()
    tracking = serializers.JSONField()


def _line_key(params: Any) -> tuple[str, str]:
    source_type, line = params.get("source_type", ""), params.get("source_line", "")
    if source_type not in LINE_SOURCES or not line:
        raise ValidationError({"source_type": [_("Give the source document type and line.")]})
    return source_type, str(line)


def _line_body(row: LineTracking | None, source_type: str, line: str) -> dict[str, Any]:
    return {
        "source_type": source_type,
        "source_line": line,
        "tracking": row.tracking if row is not None else {},
    }


class LineTrackingView(APIView):
    queryset = LineTracking._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_line_tracking_get",
        summary="Batches / serial numbers chosen for a document line",
        parameters=[
            OpenApiParameter("source_type", OpenApiTypes.STR, required=True),
            OpenApiParameter("source_line", OpenApiTypes.UUID, required=True),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        source_type, line = _line_key(request.query_params)
        row = LineTracking.objects.filter(source_type=source_type, source_line_id=line).first()
        return Response(_line_body(row, source_type, line))

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_line_tracking_put",
        summary="Choose the batches / serial numbers of a document line",
        request=LineTrackingSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        given = LineTrackingSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        data = given.validated_data
        source_type, line = data["source_type"], str(data["source_line"])

        def store() -> Response:
            parsed = Tracking.parse(data["tracking"])
            if parsed is None:
                raise InventoryError(
                    _("Choose at least one batch or serial number."),
                    code="inventory.tracking.invalid",
                )
            row, _made = LineTracking.objects.update_or_create(
                organisation=current_org(),
                source_type=source_type,
                source_line_id=line,
                defaults={"tracking": parsed.as_json()},
            )
            return Response(_line_body(row, source_type, line))

        return guarded(store)

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_line_tracking_delete",
        summary="Clear the batches / serial numbers chosen for a document line",
        parameters=[
            OpenApiParameter("source_type", OpenApiTypes.STR, required=True),
            OpenApiParameter("source_line", OpenApiTypes.UUID, required=True),
        ],
        responses={204: None},
    )
    def delete(self, request: Request, org: Any) -> Response:
        source_type, line = _line_key(request.query_params)
        LineTracking.objects.filter(source_type=source_type, source_line_id=line).delete()
        return Response(status=204)
