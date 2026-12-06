"""Stock levels, read only (W-01-T17, H-03): on hand / reserved / on order per item and location."""

from __future__ import annotations

from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.inventory.models import StockLevel
from numo9.rbac.drf import requires_permission

from ..pagination import Filters, paginate, parse_uuid
from ..views import PublicAPIView
from .base import list_parameters, page_of

READ, VIEW = "inventory.items.read", "inventory.stock.view"


class StockLevelSerializer(serializers.Serializer[Any]):
    item_id = serializers.UUIDField()
    item_code = serializers.CharField()
    location_id = serializers.UUIDField()
    location_code = serializers.CharField()
    qty_on_hand = serializers.CharField()
    qty_reserved = serializers.CharField()
    qty_on_order = serializers.CharField()
    qty_available = serializers.CharField()
    updated_at = serializers.DateTimeField()


def _qty(value: Any) -> str:
    return f"{value:.4f}"


def stock_level_body(level: StockLevel) -> dict[str, Any]:
    return {
        "item_id": str(level.item.public_id),
        "item_code": level.item.code,
        "location_id": str(level.location.public_id),
        "location_code": level.location.code,
        "qty_on_hand": _qty(level.qty_on_hand),
        "qty_reserved": _qty(level.qty_reserved),
        "qty_on_order": _qty(level.qty_on_order),
        "qty_available": _qty(level.qty_on_hand - level.qty_reserved),
        "updated_at": level.updated_at.isoformat(),
    }


def _rows() -> QuerySet[StockLevel]:
    return StockLevel.objects.select_related("item", "location")


class StockLevelList(PublicAPIView):
    queryset = StockLevel._base_manager.none()
    required_scope = "inventory:read"

    @requires_permission(VIEW)
    @requires_feature(READ)
    @extend_schema(
        operation_id="stock_levels_list",
        summary="Stock levels per item and location",
        parameters=[
            *list_parameters(),
            OpenApiParameter("item_id", str),
            OpenApiParameter("location_id", str),
        ],
        responses={200: page_of(StockLevelSerializer, "StockLevel")},
        tags=["Inventory"],
    )
    def get(self, request: Request) -> Response:
        rows = _rows()
        extra: dict[str, Any] = {}
        for name, lookup in (
            ("item_id", "item__public_id"),
            ("location_id", "location__public_id"),
        ):
            value = parse_uuid(request.query_params, name)
            if value is not None:
                rows = rows.filter(**{lookup: value})
                extra[name] = str(value)
        return paginate(request, rows, stock_level_body, Filters(), extra)
