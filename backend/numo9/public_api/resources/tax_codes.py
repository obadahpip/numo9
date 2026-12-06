"""``GET /tax-codes`` and ``GET /tax-codes/{id}`` — tax codes with their components (W-01-T12)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import Prefetch, Q, QuerySet
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tax.models import TaxCode, TaxCodeComponent, TaxCodeType, TaxSide

from ..drf import requires_scope
from ..pagination import Filters, paginate
from ..views import PublicAPIView
from .base import list_parameters, one, page_of, rate

READ = "tax.codes.read"
VIEW = "tax.codes.view"
FILTERS = Filters(
    statuses={"active": Q(archived_at__isnull=True), "archived": Q(archived_at__isnull=False)}
)


class ComponentSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    name = serializers.CharField()
    kind = serializers.CharField()
    rate = serializers.CharField(help_text='Percent, e.g. "13"')
    recoverable_pct = serializers.CharField(allow_null=True)


class TaxCodeSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    code = serializers.CharField(help_text="Stable key used on document lines")
    version = serializers.IntegerField()
    name = serializers.CharField()
    side = serializers.ChoiceField(choices=TaxSide.choices)
    type = serializers.ChoiceField(choices=TaxCodeType.choices)
    province = serializers.CharField(allow_blank=True)
    effective_from = serializers.DateField()
    effective_to = serializers.DateField(allow_null=True)
    archived = serializers.BooleanField()
    rate = serializers.CharField(help_text="Sum of the components' rates, percent")
    components = ComponentSerializer(many=True)
    updated_at = serializers.DateTimeField()


def tax_code_body(code: TaxCode) -> dict[str, Any]:
    parts = list(code.components.all())
    return {
        "id": str(code.public_id),
        "code": code.code,
        "version": code.version,
        "name": code.name,
        "side": code.side,
        "type": code.type,
        "province": code.province,
        "effective_from": code.effective_from.isoformat(),
        "effective_to": code.effective_to.isoformat() if code.effective_to else None,
        "archived": code.archived_at is not None,
        "rate": rate(sum((p.component.rate for p in parts), Decimal("0"))),
        "components": [
            {
                "key": p.component.key,
                "name": p.component.name,
                "kind": p.component.kind,
                "rate": rate(p.component.rate),
                "recoverable_pct": rate(p.recoverable_pct),
            }
            for p in parts
        ],
        "updated_at": code.updated_at.isoformat(),
    }


def _rows() -> QuerySet[TaxCode]:
    parts = TaxCodeComponent.objects.select_related("component").order_by("position")
    return TaxCode.objects.prefetch_related(Prefetch("components", queryset=parts))


class TaxCodeList(PublicAPIView):
    queryset = TaxCode._base_manager.none()

    @requires_permission(VIEW)
    @requires_feature(READ)
    @requires_scope("tax:read")
    @extend_schema(
        operation_id="tax_codes_list",
        summary="Tax codes and their versions",
        parameters=[
            *list_parameters(["active", "archived"]),
            OpenApiParameter("side", str, enum=list(TaxSide.values)),
        ],
        responses={200: page_of(TaxCodeSerializer, "TaxCode")},
        tags=["Tax"],
    )
    def get(self, request: Request) -> Response:
        rows = _rows()
        side = request.query_params.get("side")
        extra: dict[str, Any] = {}
        if side:
            if side not in TaxSide.values:
                raise serializers.ValidationError({"side": [_("Use sales or purchase.")]})
            rows = rows.filter(side=side)
            extra["side"] = side
        return paginate(request, rows, tax_code_body, FILTERS, extra)


class TaxCodeDetail(PublicAPIView):
    queryset = TaxCode._base_manager.none()

    @requires_permission(VIEW)
    @requires_feature(READ)
    @requires_scope("tax:read")
    @extend_schema(
        operation_id="tax_codes_get",
        summary="One tax code version",
        responses={200: TaxCodeSerializer},
        tags=["Tax"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return Response(tax_code_body(one(_rows(), public_id)))
