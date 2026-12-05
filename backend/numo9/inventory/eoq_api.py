"""EOQ APIs (H-11-T11), under ``/api/v1/o/<org>/inventory/``.

- ``eoq-parameters?q=&limit=&offset=`` — ``GET`` the active tracked items (code order, paged) with
  their every-location row and any location rows of EOQ parameters (a row without ``id`` = none
  yet: the organisation defaults apply), the preferred supplier's lead time and the settings;
  ``PUT {rows: [{item, location, annual_demand, demand_source, demand_sigma, ordering_cost,
  holding_mode, holding_cost, service_level, safety_stock, lead_time_days, remove}]}`` — the bulk
  edit, **all or nothing**: every row validated (codes ``inventory.eoq.*``), refusals listed per row
  ``{"code", "detail", "errors": [{"row", "field", "code", "detail"}]}``; a typed annual demand
  makes ``demand_source`` manual unless given; ``remove`` soft-deletes the row; audited;
- ``eoq-parameters/derive`` — ``POST {items: [ids], location}``: "Derive from history" — D and σ
  from H-10 (velocity × 365) written on each item's row (created when missing), ``demand_source``
  derived → the rows;
- ``eoq/suggest?item=&location=`` — ``GET`` the EOQ engine's answer for one item: status, message,
  EOQ, safety stock, reorder point, suggested qty, the formula versions and the explanation;
- ``eoq-settings`` — ``GET`` / ``PUT`` the organisation defaults (lead time, service level,
  ordering cost, holding %, derive window, auto-draft, weekly digest).

Feature keys ``inventory.eoq.read`` / ``.write``; permissions ``inventory.stock.view`` /
``.manage``. The Formula Registry's own routes are ``/formulas/…`` (``numo9.formulas.api``).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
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

from .api import item_ref, location_ref, num, one_location
from .eoq_models import (
    DERIVE_WINDOWS,
    DemandSource,
    EoqParameters,
    EoqSettings,
    HoldingMode,
)
from .models import InventoryError, Location
from .permissions import STOCK_MANAGE, STOCK_VIEW

EOQ_READ = "inventory.eoq.read"
EOQ_WRITE = "inventory.eoq.write"
PARAM_FIELDS = (
    "annual_demand",
    "demand_sigma",
    "ordering_cost",
    "holding_mode",
    "holding_cost",
    "service_level",
    "safety_stock",
    "lead_time_days",
)
MAX_PAGE = 200


def _org() -> Any:
    found = current_org()
    if found is None:
        raise NotFound()
    return found


def _dec(value: Any) -> str | None:
    return num(value) if value is not None else None


def params_body(row: EoqParameters | None, item: Item, location: Location | None) -> dict[str, Any]:
    return {
        "id": str(row.public_id) if row is not None else None,
        "item": item_ref(item),
        "location": location_ref(location) if location is not None else None,
        "annual_demand": _dec(row.annual_demand) if row else None,
        "demand_source": row.demand_source if row else DemandSource.MANUAL,
        "demand_sigma": _dec(row.demand_sigma) if row else None,
        "ordering_cost": _dec(row.ordering_cost) if row else None,
        "holding_mode": row.holding_mode if row else HoldingMode.PERCENT,
        "holding_cost": _dec(row.holding_cost) if row else None,
        "service_level": _dec(row.service_level) if row else None,
        "safety_stock": _dec(row.safety_stock) if row else None,
        "lead_time_days": row.lead_time_days if row else None,
        "derived_at": row.derived_at.isoformat() if row and row.derived_at else None,
        "derivation": row.derivation if row else {},
    }


def settings_body(found: EoqSettings) -> dict[str, Any]:
    return {
        "default_lead_time_days": found.default_lead_time_days,
        "default_service_level": num(found.default_service_level),
        "default_ordering_cost": _dec(found.default_ordering_cost),
        "default_holding_pct": num(found.default_holding_pct),
        "derive_window": found.derive_window,
        "auto_draft": found.auto_draft,
        "digest_enabled": found.digest_enabled,
    }


def _supplier_leads(item_ids: list[int]) -> dict[int, int | None]:
    from numo9.items.models import ItemSupplier

    return {
        int(link.item_id): link.lead_time_days
        for link in ItemSupplier.objects.filter(
            item_id__in=item_ids, preferred=True, deleted_at__isnull=True
        )
    }


def _items(request: Request) -> tuple[list[Item], int]:
    rows = Item.objects.filter(deleted_at__isnull=True, status="active", is_tracked=True)
    q = (request.query_params.get("q") or "").strip()
    if q:
        rows = rows.filter(Q(code__icontains=q) | Q(name__icontains=q) | Q(sku__icontains=q))
    try:
        limit = min(max(int(request.query_params.get("limit", 50)), 1), MAX_PAGE)
        offset = max(int(request.query_params.get("offset", 0)), 0)
    except ValueError:
        raise ValidationError({"limit": [_("Enter whole numbers for limit and offset.")]}) from None
    total = rows.count()
    found = list(rows.select_related("base_unit").order_by("code", "pk")[offset : offset + limit])
    return found, total


def grid_rows(items: list[Item]) -> list[dict[str, Any]]:
    ids = [i.pk for i in items]
    saved: dict[int, list[EoqParameters]] = {}
    for row in EoqParameters.objects.filter(
        item_id__in=ids, deleted_at__isnull=True
    ).select_related("location"):
        saved.setdefault(int(row.item_id), []).append(row)
    leads = _supplier_leads(ids)
    out: list[dict[str, Any]] = []
    for item in items:
        mine = saved.get(item.pk, [])
        every = next((r for r in mine if r.location_id is None), None)
        out.append({**params_body(every, item, None), "supplier_lead_time": leads.get(item.pk)})
        for row in sorted(
            (r for r in mine if r.location is not None),
            key=lambda r: str(getattr(r.location, "code", "")),
        ):
            body = params_body(row, item, row.location)
            out.append({**body, "supplier_lead_time": leads.get(item.pk)})
    return out


class RowSerializer(serializers.Serializer[Any]):
    item = serializers.UUIDField()
    location = serializers.UUIDField(required=False, allow_null=True, default=None)
    annual_demand = serializers.DecimalField(
        max_digits=18, decimal_places=4, required=False, allow_null=True
    )
    demand_source = serializers.ChoiceField(choices=DemandSource.choices, required=False)
    demand_sigma = serializers.DecimalField(
        max_digits=18, decimal_places=4, required=False, allow_null=True
    )
    ordering_cost = serializers.DecimalField(
        max_digits=18, decimal_places=4, required=False, allow_null=True
    )
    holding_mode = serializers.ChoiceField(choices=HoldingMode.choices, required=False)
    holding_cost = serializers.DecimalField(
        max_digits=18, decimal_places=4, required=False, allow_null=True
    )
    service_level = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True
    )
    safety_stock = serializers.DecimalField(
        max_digits=24, decimal_places=6, required=False, allow_null=True
    )
    lead_time_days = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    remove = serializers.BooleanField(required=False, default=False)


class BulkSerializer(serializers.Serializer[Any]):
    rows = RowSerializer(many=True, allow_empty=False)


class DeriveSerializer(serializers.Serializer[Any]):
    items = serializers.ListField(child=serializers.UUIDField(), allow_empty=False, max_length=500)
    location = serializers.UUIDField(required=False, allow_null=True, default=None)


class SettingsSerializer(serializers.Serializer[Any]):
    default_lead_time_days = serializers.IntegerField(min_value=0, max_value=730)
    default_service_level = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal(50), max_value=Decimal("99.99")
    )
    default_ordering_cost = serializers.DecimalField(
        max_digits=18, decimal_places=4, allow_null=True, min_value=Decimal(0)
    )
    default_holding_pct = serializers.DecimalField(
        max_digits=6, decimal_places=2, min_value=Decimal("0.01")
    )
    derive_window = serializers.ChoiceField(choices=[(w, str(w)) for w in DERIVE_WINDOWS])
    auto_draft = serializers.BooleanField()
    digest_enabled = serializers.BooleanField()


def _row_errors(number: int, error: DjangoValidationError) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    items = error.error_dict.items() if hasattr(error, "error_dict") else [("", error.error_list)]
    for field, errors in items:
        for one in errors:
            rows.append(
                {"row": number, "field": field, "code": one.code, "detail": str(one.messages[0])}
            )
    return rows


class EoqParametersView(APIView):
    queryset = EoqParameters._base_manager.none()  # tenant sweep: rows of EoqParameters

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(EOQ_READ)
    @extend_schema(
        operation_id="inventory_eoq_parameters_list",
        summary="EOQ parameters of the tracked items (every-location and location rows)",
        parameters=[
            OpenApiParameter("q", OpenApiTypes.STR),
            OpenApiParameter("limit", OpenApiTypes.INT),
            OpenApiParameter("offset", OpenApiTypes.INT),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .eoq_derive import settings_of

        items, total = _items(request)
        return Response(
            {
                "count": total,
                "results": grid_rows(items),
                "settings": settings_body(settings_of(_org())),
            }
        )

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(EOQ_WRITE)
    @extend_schema(
        operation_id="inventory_eoq_parameters_bulk",
        summary="Bulk edit EOQ parameters (all rows or none; audited)",
        request=BulkSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        given = BulkSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        wanted = given.validated_data["rows"]
        items = {
            i.public_id: i
            for i in Item.objects.filter(
                public_id__in=[r["item"] for r in wanted], deleted_at__isnull=True
            )
        }
        errors: list[dict[str, Any]] = []
        touched: list[Item] = []
        organisation = _org()
        seen: set[tuple[Any, Any]] = set()
        with transaction.atomic():
            for number, row in enumerate(wanted):
                item = items.get(row["item"])
                if item is None:
                    errors.append(
                        {"row": number, "field": "item", "code": "inventory.eoq.item",
                         "detail": _("That item doesn't exist.")}
                    )  # fmt: skip
                    continue
                if (row["item"], row["location"]) in seen:
                    errors.append(
                        {"row": number, "field": "location", "code": "inventory.eoq.duplicate",
                         "detail": _("Each item and location can appear once.")}
                    )  # fmt: skip
                    continue
                seen.add((row["item"], row["location"]))
                try:
                    location = one_location(row["location"]) if row["location"] else None
                except ValidationError:
                    errors.append(
                        {"row": number, "field": "location", "code": "inventory.eoq.location",
                         "detail": _("This location doesn't exist.")}
                    )  # fmt: skip
                    continue
                found = (
                    EoqParameters.objects.select_for_update()
                    .filter(item=item, location=location, deleted_at__isnull=True)
                    .first()
                )
                if row.get("remove"):
                    if found is not None:
                        found.soft_delete()
                    touched.append(item)
                    continue
                found = found or EoqParameters(
                    organisation=organisation,
                    item=item,
                    location=location,
                    created_by=request.user if request.user.is_authenticated else None,
                )
                for name in PARAM_FIELDS:
                    if name in row:
                        setattr(found, name, row[name])
                if "demand_source" in row:
                    found.demand_source = row["demand_source"]
                elif "annual_demand" in row:
                    found.demand_source = DemandSource.MANUAL
                try:
                    found.save()
                except DjangoValidationError as error:
                    errors.extend(_row_errors(number, error))
                    continue
                touched.append(item)
            if errors:
                transaction.set_rollback(True)
        if errors:
            first = errors[0]
            return Response(
                {"code": first["code"], "detail": first["detail"], "errors": errors}, status=400
            )
        unique = list({i.pk: i for i in touched}.values())
        return Response({"results": grid_rows(sorted(unique, key=lambda i: i.code))})


class EoqDeriveView(APIView):
    queryset = EoqParameters._base_manager.none()

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(EOQ_WRITE)
    @extend_schema(
        operation_id="inventory_eoq_parameters_derive",
        summary="Derive annual demand and σ from sales history (H-10 velocity × 365)",
        request=DeriveSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .eoq_derive import derive, settings_of, store, today_of, window_velocities

        given = DeriveSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        organisation = _org()
        ref = given.validated_data["location"]
        location = one_location(ref) if ref else None
        items = list(
            Item.objects.filter(
                public_id__in=given.validated_data["items"],
                deleted_at__isnull=True,
                is_tracked=True,
            ).order_by("code")
        )
        if not items:
            raise ValidationError({"items": [_("Choose tracked items to derive.")]})
        found_settings = settings_of(organisation)
        day = today_of(organisation)
        pairs = window_velocities(organisation, as_at=day, window=int(found_settings.derive_window))
        try:
            with transaction.atomic():
                for item in items:
                    row = EoqParameters.objects.filter(
                        item=item, location=location, deleted_at__isnull=True
                    ).first() or EoqParameters(
                        organisation=organisation,
                        item=item,
                        location=location,
                        created_by=request.user if request.user.is_authenticated else None,
                    )
                    derived = derive(
                        organisation, item, location, params=row, as_at=day,
                        settings=found_settings, pairs_map=pairs,
                    )  # fmt: skip
                    store(row, derived)
        except InventoryError as error:
            response: Response = error.as_response()
            return response
        return Response({"count": len(items), "results": grid_rows(items)})


class EoqSuggestView(APIView):
    queryset = EoqParameters._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(EOQ_READ)
    @extend_schema(
        operation_id="inventory_eoq_suggest",
        summary="The EOQ engine's suggestion for one item (with the explanation)",
        parameters=[
            OpenApiParameter("item", OpenApiTypes.UUID, required=True),
            OpenApiParameter("location", OpenApiTypes.UUID),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .eoq import EoqEngine

        ref = request.query_params.get("item")
        item = (
            Item.objects.filter(public_id=ref, deleted_at__isnull=True).first()
            if ref and _is_uuid(ref)
            else None
        )
        if item is None:
            raise ValidationError({"item": [_("Choose an item.")]})
        where = request.query_params.get("location")
        location = one_location(where) if where else None
        result = EoqEngine(_org()).suggest(item, location)
        return Response(
            {
                "item": item_ref(item),
                "location": location_ref(location) if location is not None else None,
                **result.explanation(),
                "versions": result.versions,
            }
        )


def _is_uuid(value: str) -> bool:
    import uuid

    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


class EoqSettingsView(APIView):
    queryset = EoqSettings._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(EOQ_READ)
    @extend_schema(
        operation_id="inventory_eoq_settings_get",
        summary="EOQ settings (defaults, auto-draft, weekly digest)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .eoq_derive import settings_of

        return Response(settings_body(settings_of(_org())))

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(EOQ_WRITE)
    @extend_schema(
        operation_id="inventory_eoq_settings_put",
        summary="Change the EOQ settings (audited)",
        request=SettingsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        from .eoq_derive import settings_of

        given = SettingsSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        found = settings_of(_org())
        for name, value in given.validated_data.items():
            setattr(found, name, value)
        found.save()
        return Response(settings_body(found))
