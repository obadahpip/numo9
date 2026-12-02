"""Assembly APIs (H-08-T07), under ``/api/v1/o/<org>/inventory/``.

Bills of materials:

- ``boms`` — ``GET`` the versions (``?item=`` an assembled item, ``?status=`` draft / active /
  archived); ``POST`` a draft ``{item, effective_from, notes, labour_cost, absorption_account,
  lines: [{component, qty, scrap_pct, notes}]}`` (qty per assembled unit in the component's base
  unit).
- ``boms/<id>`` — ``GET`` (with its lines); ``PATCH`` a draft (lines, when given, replace its
  lines); ``DELETE`` a draft.
- ``boms/<id>/activate``, ``/archive`` — ``POST``; ``boms/<id>/new-version`` — ``POST``
  ``{effective_from}``: a draft copy to edit.
- ``boms/<id>/roll-up`` — ``GET`` ``?location=`` (default location), ``?quantity=`` (1),
  ``?date=`` (today): needed quantity, current unit cost and cost per component, components,
  labour, total and cost per unit.
- ``boms/<id>/max-buildable`` — ``GET`` ``?location=``: whole units buildable from the stock on
  hand there, the limiting component, and per component on hand, gross quantity per unit, units
  it allows and whether it may be back-ordered.

Builds:

- ``builds`` — ``GET`` (``?status=``, ``?item=``, ``?q=`` number or reference); ``POST`` a draft
  ``{item, bom?, quantity, location?, date?, labour_amount?, absorption_account?, tracking?,
  lines?: [{component, tracking}], reference, notes}`` (the bill in force on the date unless
  ``bom``; labour defaults to the bill's).
- ``builds/<id>`` — ``GET``; ``PATCH`` a draft (``version`` checked when sent); ``DELETE`` a
  draft.
- ``builds/<id>/post`` — ``POST``: components issued, finished goods received (409 when a
  component is short: ``inventory.build.insufficient`` with ``shortages``; 423 on a locked date).
- ``builds/<id>/unbuild`` — ``POST`` ``{reason, date}``: the build reversed.

Features ``inventory.items.read`` / ``.write``; permissions ``inventory.stock.view`` (read),
``inventory.stock.manage`` (bills and draft builds), ``inventory.stock.post`` (post / unbuild:
they move stock and post journals).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db.models import Count, Q
from django.utils import timezone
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
from numo9.ledger.models import Account
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import assemblies
from .api import READ, WRITE, item_ref, journal_ref, location_ref, money, num, one_location
from .assembly_builds import BuildShortage, draft_build, post_build, unbuild, update_build
from .assembly_models import (
    AssemblyBuild,
    AssemblyBuildLine,
    BillOfMaterials,
    BomLine,
    BomStatus,
)
from .assembly_rollup import max_buildable, roll_up
from .documents_api import ReverseSerializer, guarded
from .models import InventoryError, StockDocumentStatus
from .permissions import STOCK_MANAGE, STOCK_POST, STOCK_VIEW

MAX_LIMIT = 500


# ---- references ----------------------------------------------------------------------------------


def _item(ref: Any, field: str) -> Item:
    found: Item | None = Item.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ValidationError({field: [_("This item doesn't exist.")]})
    return found


def _account(ref: Any) -> Account | None:
    if not ref:
        return None
    found: Account | None = Account.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ValidationError({"absorption_account": [_("This account doesn't exist.")]})
    return found


def _decimal(value: Any, field: str) -> Decimal:
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValidationError({field: [_("Enter a number.")]}) from None
    if not number.is_finite():
        raise ValidationError({field: [_("Enter a number.")]})
    return number


def _account_ref(account: Any) -> dict[str, Any] | None:
    if account is None:
        return None
    return {"id": str(account.public_id), "code": account.code, "name": str(account)}


def _person(user: Any) -> str | None:
    return (getattr(user, "name", "") or getattr(user, "email", "")) if user else None


def _location(request: Request) -> Any:
    ref = request.query_params.get("location")
    if ref:
        return one_location(ref)
    from .locations import default_location

    return default_location(current_org())


def _date(raw: Any, field: str = "date") -> dt.date:
    if not raw:
        return timezone.localdate()
    try:
        return dt.date.fromisoformat(str(raw))
    except ValueError:
        raise ValidationError({field: [_("Use a date like 2026-11-30.")]}) from None


# ---- bills of materials --------------------------------------------------------------------------


class BomLineSerializer(serializers.Serializer[Any]):
    component = serializers.UUIDField()
    qty = serializers.CharField()
    scrap_pct = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(max_length=200, allow_blank=True, required=False)


class BomSerializer(serializers.Serializer[Any]):
    item = serializers.UUIDField(required=False)
    effective_from = serializers.DateField(required=False)
    notes = serializers.CharField(allow_blank=True, required=False)
    labour_cost = serializers.CharField(required=False, allow_blank=True)
    absorption_account = serializers.UUIDField(required=False, allow_null=True)
    lines = BomLineSerializer(many=True, required=False)


class NewVersionSerializer(serializers.Serializer[Any]):
    effective_from = serializers.DateField(required=False)


def _bom_lines(rows: list[dict[str, Any]]) -> list[assemblies.BomLineInput]:
    return [
        assemblies.BomLineInput(
            _item(row["component"], "lines"),
            _decimal(row["qty"], "lines"),
            _decimal(row.get("scrap_pct") or 0, "lines"),
            row.get("notes", ""),
        )
        for row in rows
    ]


def bom_body(bom: BillOfMaterials, *, lines: bool = True) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": str(bom.public_id),
        "item": item_ref(bom.item),
        "version": bom.version,
        "effective_from": bom.effective_from.isoformat(),
        "status": bom.status,
        "notes": bom.notes,
        "labour_cost": num(bom.labour_cost),
        "absorption_account": _account_ref(bom.absorption_account),
        "builds": AssemblyBuild.objects.filter(bom=bom).count(),
    }
    if lines:
        body["lines"] = [
            {
                "id": str(row.public_id),
                "position": row.position,
                "component": {
                    **item_ref(row.component),
                    "tracking_mode": row.component.tracking_mode,
                },
                "qty": num(row.qty),
                "scrap_pct": num(row.scrap_pct),
                "gross_qty": num(row.gross_qty),
                "notes": row.notes,
            }
            for row in BomLine.objects.filter(bom=bom).select_related("component__base_unit")
        ]
    return body


class _Boms(APIView):
    queryset = BillOfMaterials._base_manager.none()

    @staticmethod
    def one(public_id: Any) -> BillOfMaterials:
        found: BillOfMaterials | None = (
            BillOfMaterials.objects.filter(public_id=public_id, deleted_at__isnull=True)
            .select_related("item__base_unit", "absorption_account")
            .first()
        )
        if found is None:
            raise NotFound
        return found


class BomListView(_Boms):
    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_boms_list",
        summary="Bills of materials (versions)",
        parameters=[
            OpenApiParameter("item", OpenApiTypes.UUID),
            OpenApiParameter("status", str, enum=BomStatus.values),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = BillOfMaterials.objects.filter(deleted_at__isnull=True).select_related(
            "item__base_unit", "absorption_account"
        )
        params = request.query_params
        if params.get("item"):
            rows = rows.filter(item=_item(params["item"], "item"))
        status = (params.get("status") or "").strip()
        if status:
            if status not in BomStatus.values:
                raise ValidationError({"status": [_("Use draft, active or archived.")]})
            rows = rows.filter(status=status)
        page = rows.order_by("item__code", "-version")[:MAX_LIMIT]
        return Response({"results": [bom_body(b, lines=False) for b in page]})

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_boms_create",
        summary="Save a draft bill of materials version",
        request=BomSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = BomSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        if "item" not in data:
            raise ValidationError({"item": [_("Choose the assembled item.")]})
        item = _item(data["item"], "item")
        lines = _bom_lines(data.get("lines", []))
        account = _account(data.get("absorption_account"))
        return guarded(
            lambda: Response(
                bom_body(
                    assemblies.create_bom(
                        item,
                        effective_from=data.get("effective_from") or timezone.localdate(),
                        lines=lines,
                        notes=data.get("notes", ""),
                        labour_cost=data.get("labour_cost") or 0,
                        absorption_account=account,
                        user=request.user,
                    )
                ),
                status=201,
            )
        )


class BomDetailView(_Boms):
    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="inventory_boms_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(bom_body(self.one(public_id)))

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_boms_update",
        summary="Edit a draft bill of materials version",
        request=BomSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        bom = self.one(public_id)
        incoming = BomSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        changes: dict[str, Any] = {}
        for field in ("effective_from", "notes", "labour_cost"):
            if field in data:
                changes[field] = data[field]
        if "absorption_account" in data:
            changes["absorption_account"] = _account(data["absorption_account"])
        if "lines" in data:
            changes["lines"] = _bom_lines(data["lines"])
        return guarded(lambda: Response(bom_body(assemblies.update_bom(bom, **changes))))

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="inventory_boms_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        bom = self.one(public_id)

        def act() -> Response:
            assemblies.delete_draft(bom)
            return Response(status=204)

        return guarded(act)


class BomActivateView(_Boms):
    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_boms_activate",
        summary="Put a draft version in force from its effective date",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        bom = self.one(public_id)
        return guarded(lambda: Response(bom_body(assemblies.activate(bom))))


class BomArchiveView(_Boms):
    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_boms_archive",
        summary="Archive a version",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        bom = self.one(public_id)
        return guarded(lambda: Response(bom_body(assemblies.archive(bom))))


class BomNewVersionView(_Boms):
    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_boms_new_version",
        summary="Copy a version into a new draft",
        request=NewVersionSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        bom = self.one(public_id)
        incoming = NewVersionSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        day = incoming.validated_data.get("effective_from")
        return guarded(
            lambda: Response(
                bom_body(assemblies.new_version(bom, effective_from=day, user=request.user)),
                status=201,
            )
        )


class BomRollUpView(_Boms):
    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_boms_roll_up",
        summary="Cost roll-up at current costs (preview)",
        parameters=[
            OpenApiParameter("location", OpenApiTypes.UUID),
            OpenApiParameter("quantity", str),
            OpenApiParameter("date", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        bom = self.one(public_id)
        location = _location(request)
        quantity = _decimal(request.query_params.get("quantity") or 1, "quantity")
        if quantity <= 0:
            raise ValidationError({"quantity": [_("Enter a quantity above zero.")]})
        result = roll_up(bom, location, quantity, _date(request.query_params.get("date")))
        return Response(
            {
                "bom": str(bom.public_id),
                "location": location_ref(location),
                "quantity": num(result.quantity),
                "lines": [
                    {
                        "component": item_ref(row.line.component),
                        "qty": num(row.line.qty),
                        "scrap_pct": num(row.line.scrap_pct),
                        "needed": num(row.needed),
                        "unit_cost": num(row.unit_cost),
                        "cost": money(row.cost),
                    }
                    for row in result.lines
                ],
                "components": money(result.components),
                "labour": money(result.labour),
                "total": money(result.total),
                "unit_cost": num(result.unit_cost),
            }
        )


class BomMaxBuildableView(_Boms):
    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_boms_max_buildable",
        summary="Whole units buildable from stock on hand, with the limiting component",
        parameters=[OpenApiParameter("location", OpenApiTypes.UUID)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        bom = self.one(public_id)
        location = _location(request)
        result = max_buildable(bom, location)
        return Response(
            {
                "bom": str(bom.public_id),
                "location": location_ref(location),
                "quantity": num(result.quantity) if result.quantity is not None else None,
                "limiting": item_ref(result.limiting.component) if result.limiting else None,
                "components": [
                    {
                        "component": item_ref(row.line.component),
                        "on_hand": num(row.on_hand),
                        "gross_qty": num(row.gross_per_unit),
                        "can_build": num(row.can_build) if row.can_build is not None else None,
                        "backorder_allowed": row.backorder_allowed,
                    }
                    for row in result.components
                ],
            }
        )


# ---- builds --------------------------------------------------------------------------------------


class BuildLineSerializer(serializers.Serializer[Any]):
    component = serializers.UUIDField()
    tracking = serializers.JSONField(required=False)


class BuildSerializer(serializers.Serializer[Any]):
    item = serializers.UUIDField(required=False)
    bom = serializers.UUIDField(required=False, allow_null=True)
    quantity = serializers.CharField(required=False)
    location = serializers.UUIDField(required=False)
    date = serializers.DateField(required=False)
    labour_amount = serializers.CharField(required=False, allow_blank=True)
    absorption_account = serializers.UUIDField(required=False, allow_null=True)
    tracking = serializers.JSONField(required=False)
    lines = BuildLineSerializer(many=True, required=False)
    reference = serializers.CharField(max_length=100, allow_blank=True, required=False)
    notes = serializers.CharField(allow_blank=True, required=False)
    version = serializers.IntegerField(required=False)


def build_body(build: AssemblyBuild) -> dict[str, Any]:
    lines = list(
        AssemblyBuildLine.objects.filter(build=build).select_related("component__base_unit")
    )
    from .assembly_rollup import on_hand_at

    held = on_hand_at([line.component for line in lines], build.location)
    return {
        "id": str(build.public_id),
        "number": build.number,
        "status": build.status,
        "date": build.date.isoformat(),
        "reference": build.reference,
        "notes": build.notes,
        "version": build.version,
        "item": {**item_ref(build.item), "tracking_mode": build.item.tracking_mode},
        "bom": {"id": str(build.bom.public_id), "version": build.bom.version},
        "location": location_ref(build.location),
        "quantity": num(build.quantity),
        "tracking": build.tracking or {},
        "labour_amount": money(build.labour_amount),
        "absorption_account": _account_ref(build.absorption_account),
        "components_cost": money(build.components_cost),
        "total_cost": money(build.total_cost),
        "unit_cost": num(build.unit_cost),
        "journal": journal_ref(build.journal_entry),
        "labour_journal": journal_ref(build.labour_entry),
        "posted_at": build.posted_at.isoformat() if build.posted_at else None,
        "posted_by": _person(build.posted_by),
        "reversed_at": build.reversed_at.isoformat() if build.reversed_at else None,
        "reversed_by": _person(build.reversed_by),
        "reversal_reason": build.reversal_reason,
        "reversal_date": build.reversal_date.isoformat() if build.reversal_date else None,
        "lines": [
            {
                "id": str(line.public_id),
                "position": line.position,
                "component": {
                    **item_ref(line.component),
                    "tracking_mode": line.component.tracking_mode,
                },
                "qty_per_unit": num(line.qty_per_unit),
                "scrap_pct": num(line.scrap_pct),
                "needed": num(line.needed_qty),
                "on_hand": num(held.get(line.component_id, Decimal(0))),
                "tracking": line.tracking or {},
                "unit_cost": num(line.unit_cost),
                "total_cost": money(line.total_cost),
            }
            for line in lines
        ],
        "movements_url": (
            f"movements?source_type=inventory.assembly_build&source_id={build.public_id}"
        ),
    }


def _component_tracking(rows: list[dict[str, Any]]) -> dict[int, Any]:
    return {_item(row["component"], "lines").pk: row.get("tracking") for row in rows}


def _shortage_response(error: BuildShortage) -> Response:
    response: Response = error.as_response()
    response.data["shortages"] = [
        {
            "component": item_ref(s.component),
            "on_hand": num(s.on_hand),
            "needed": num(s.needed),
        }
        for s in error.shortages
    ]
    return response


class _Builds(APIView):
    queryset = AssemblyBuild._base_manager.none()

    @staticmethod
    def one(public_id: Any) -> AssemblyBuild:
        found: AssemblyBuild | None = (
            AssemblyBuild.objects.filter(public_id=public_id)
            .select_related(
                "item__base_unit",
                "bom",
                "location",
                "absorption_account",
                "journal_entry",
                "labour_entry",
                "posted_by",
                "reversed_by",
            )
            .first()
        )
        if found is None:
            raise NotFound
        return found


class BuildListView(_Builds):
    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_builds_list",
        summary="Assembly builds",
        parameters=[
            OpenApiParameter("status", str, enum=StockDocumentStatus.values),
            OpenApiParameter("item", OpenApiTypes.UUID),
            OpenApiParameter("q", str),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = AssemblyBuild.objects.select_related(
            "item__base_unit", "bom", "location", "absorption_account", "journal_entry"
        )
        params = request.query_params
        status = (params.get("status") or "").strip()
        if status:
            if status not in StockDocumentStatus.values:
                raise ValidationError({"status": [_("Use draft, posted or reversed.")]})
            rows = rows.filter(status=status)
        if params.get("item"):
            rows = rows.filter(item=_item(params["item"], "item"))
        text = (params.get("q") or "").strip()
        if text:
            rows = rows.filter(Q(number__icontains=text) | Q(reference__icontains=text))
        counts = dict(
            AssemblyBuild.objects.values_list("status").annotate(n=Count("pk")).order_by()
        )
        return Response(
            {
                "results": [build_body(b) for b in rows.order_by("-date", "-pk")[:MAX_LIMIT]],
                "counts": {s: counts.get(s, 0) for s in StockDocumentStatus.values},
            }
        )

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_builds_create",
        summary="Save a draft assembly build",
        request=BuildSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = BuildSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        if "item" not in data or "quantity" not in data:
            raise ValidationError({"item": [_("Choose the assembled item and the quantity.")]})
        item = _item(data["item"], "item")
        bom = None
        if data.get("bom"):
            bom = BillOfMaterials.objects.filter(public_id=data["bom"]).first()
            if bom is None:
                raise ValidationError({"bom": [_("This bill of materials doesn't exist.")]})
        if data.get("location"):
            location = one_location(data["location"], active=True)
        else:
            from .locations import default_location

            location = default_location(current_org())
        extra: dict[str, Any] = {}
        if "labour_amount" in data:
            extra["labour_amount"] = _decimal(data["labour_amount"] or 0, "labour_amount")
        if "absorption_account" in data:
            extra["absorption_account"] = _account(data["absorption_account"])
        quantity = _decimal(data["quantity"], "quantity")
        tracking = _component_tracking(data.get("lines", []))
        return guarded(
            lambda: Response(
                build_body(
                    draft_build(
                        item,
                        quantity=quantity,
                        location=location,
                        date=data.get("date") or timezone.localdate(),
                        bom=bom,
                        tracking=data.get("tracking"),
                        component_tracking=tracking,
                        reference=data.get("reference", ""),
                        notes=data.get("notes", ""),
                        user=request.user,
                        **extra,
                    )
                ),
                status=201,
            )
        )


class BuildDetailView(_Builds):
    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="inventory_builds_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(build_body(self.one(public_id)))

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_builds_update",
        summary="Edit a draft assembly build",
        request=BuildSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        build = self.one(public_id)
        incoming = BuildSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        changes: dict[str, Any] = {}
        if "quantity" in data:
            changes["quantity"] = _decimal(data["quantity"], "quantity")
        if "location" in data:
            changes["location"] = one_location(data["location"], active=True)
        for field in ("date", "tracking", "reference", "notes", "version"):
            if field in data:
                changes[field] = data[field]
        if "labour_amount" in data:
            changes["labour_amount"] = _decimal(data["labour_amount"] or 0, "labour_amount")
        if "absorption_account" in data:
            changes["absorption_account"] = _account(data["absorption_account"])
        if "lines" in data:
            changes["component_tracking"] = _component_tracking(data["lines"])
        return guarded(lambda: Response(build_body(update_build(build, **changes))))

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="inventory_builds_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        build = self.one(public_id)
        if build.status != StockDocumentStatus.DRAFT:
            response: Response = InventoryError(
                _("A posted build can't be deleted: unbuild it instead."),
                code="inventory.document.not_draft",
            ).as_response()
            return response
        build.delete()
        return Response(status=204)


class BuildPostView(_Builds):
    @requires_permission(STOCK_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_builds_post",
        summary="Post a draft build: components issued, finished goods received",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT, 423: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        build = self.one(public_id)

        def act() -> Response:
            try:
                return Response(build_body(post_build(build, request.user)))
            except BuildShortage as error:
                return _shortage_response(error)

        return guarded(act)


class BuildUnbuildView(_Builds):
    @requires_permission(STOCK_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_builds_unbuild",
        summary="Unbuild a posted build (reason required; 423 on a locked date)",
        request=ReverseSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT, 423: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        build = self.one(public_id)
        incoming = ReverseSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        return guarded(
            lambda: Response(
                build_body(
                    unbuild(build, request.user, reason=data["reason"], date=data.get("date"))
                )
            )
        )
