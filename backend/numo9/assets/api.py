"""Fixed-asset register API (I-01-T14), under ``/api/v1/o/<org>/assets``.

- ``GET assets`` — the register: ``status`` (comma list of draft, registered, disposed — the
  tabs), ``q`` (number, name, serial number, location), ``asset_type`` (id), ``cca_class`` (class
  number), ``ordering`` (``number``, ``name``, ``cost``, ``purchase_date``, ``in_service_date``,
  ``updated_at``, with ``-``), pages of ``limit`` (1–200, 50) from ``offset``; ``status_counts``
  (the tabs' counts with the other filters applied — a tab's count equals its list) and the
  filtered ``total_cost``.
- ``POST assets`` — add an asset (draft); the type's book and CCA defaults fill what isn't given;
  ``register: true`` registers it in the same transaction.
- ``GET assets/overview`` — the register's first-open state: start date and its source (the C-05
  conversion date, I-01-T08), ``setup_required: false``, counts, ``empty`` (the first-run state).
- ``GET assets/reconciliation?as_of=`` — register ↔ GL by asset type (I-01-T13).
- ``POST assets/schedule-preview`` — the five-year preview of unsaved values (I-01-T09; the
  form's live preview), optionally starting from ``id``, an existing asset.
- ``POST assets/from-bill-line`` — ``{bill_line, count | splits, asset_type, register}``
  (I-01-T11); ``POST assets/from-document`` — ``{document, …asset fields}`` (I-01-T12).
- ``GET assets/bill-links?bill=`` — per line of a bill: whether it is coded to an asset type's
  cost account, what is left to allocate and its assets (the bill editor's "Create asset",
  I-01-T19).
- ``GET`` / ``PATCH`` / ``DELETE assets/<id>`` — a draft is edited freely; a registered asset's
  edits keep the registration rules (and are audited, I-01-T15); a disposed asset is read-only;
  only a draft is deleted (409 ``assets.asset.not_deletable``).
- ``POST assets/<id>/register`` — ``{bill_line | journal_entry + line_id}`` (I-01-T10).
- ``GET assets/<id>/schedule`` — the saved asset's preview.

Asset types and CCA classes: ``numo9.assets.types_api``. Rule refusals keep DRF's ``{field:
[messages]}`` shape with the rule codes (400); refusals of the asset's state answer **409**
``{code, detail}``. Features ``accounting.fixed_assets.read`` / ``.write`` (the plan's
``assets.register``; part of Accounting — 402 naming Accounting without it); permissions
``assets.view`` / ``assets.manage``. Cross-organisation ids are 404 (tenant manager).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q, QuerySet, Sum
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .creation import apply_type_defaults
from .models import (
    AssetsError,
    AssetStatus,
    AssetType,
    CCAClass,
    Convention,
    DepreciationMethod,
    FixedAsset,
    class_on,
)
from .permissions import ASSETS_MANAGE, ASSETS_VIEW
from .register import register_asset, source_meta
from .schedule import asset_preview, preview_json
from .start import bought_before_start, register_start, register_state

READ = "accounting.fixed_assets.read"
WRITE = "accounting.fixed_assets.write"
MAX_LIMIT, DEFAULT_LIMIT = 200, 50
ORDERINGS = ("number", "name", "cost", "purchase_date", "in_service_date", "updated_at")
#: Fields the write serializer sets directly on the asset.
PLAIN_FIELDS = (
    "number",
    "name",
    "serial_number",
    "location",
    "purchase_date",
    "in_service_date",
    "cost",
    "residual_value",
    "book_method",
    "book_rate",
    "useful_life_months",
    "convention",
    "half_year_rule",
    "aii_flag",
    "immediate_expensing",
    "opening_accum_dep",
)
#: State refusals answered with 409.
CONFLICT_CODES = frozenset(
    {"assets.asset.not_draft", "assets.asset.not_deletable", "assets.asset.read_only"}
)


# ---- output --------------------------------------------------------------------------------------


def money(value: Decimal | None) -> str | None:
    return None if value is None else f"{Decimal(value):.2f}"


def account_json(account: Any) -> dict[str, Any] | None:
    if account is None:
        return None
    return {"id": str(account.public_id), "code": account.code, "name": account.name}


def cca_json(cca: CCAClass | None) -> dict[str, Any] | None:
    if cca is None:
        return None
    return {
        "id": cca.pk,
        "class_no": cca.class_no,
        "description": cca.description,
        "rate": f"{cca.rate:.2f}" if cca.rate is not None else None,
        "method": cca.method,
        "rate_label": cca.rate_label,
        "label": cca.label,
        "half_year_rule": cca.half_year_rule,
        "aii_eligible": cca.aii_eligible,
        "immediate_expensing_eligible": cca.immediate_expensing_eligible,
        "cost_cap": money(cca.cost_cap),
        "effective_from": cca.effective_from,
        "effective_to": cca.effective_to,
    }


def source_json(asset: FixedAsset) -> dict[str, Any]:
    meta = source_meta(asset)
    if meta["kind"] == "bill":
        line = asset.source_bill_line
        assert line is not None  # noqa: S101 — kind bill
        meta["bill_line"] = str(line.public_id)
    return meta


def summary(asset: FixedAsset) -> dict[str, Any]:
    return {
        "id": str(asset.public_id),
        "number": asset.number,
        "name": asset.name,
        "asset_type": {"id": str(asset.asset_type.public_id), "name": asset.asset_type.name},
        "status": asset.status,
        "serial_number": asset.serial_number,
        "location": asset.location,
        "purchase_date": asset.purchase_date,
        "in_service_date": asset.in_service_date,
        "cost": money(asset.cost),
        "book_method": asset.book_method,
        "cca_class": (
            {
                "class_no": asset.cca_class.class_no,
                "rate": f"{asset.cca_class.rate:.2f}" if asset.cca_class.rate is not None else None,
            }
            if asset.cca_class is not None
            else None
        ),
        "source": source_json(asset),
        "updated_at": asset.updated_at,
    }


def detail(asset: FixedAsset) -> dict[str, Any]:
    body = summary(asset)
    kind = asset.asset_type
    start = register_start(asset.organisation)
    body.update(
        {
            "residual_value": money(asset.residual_value),
            "book_rate": f"{asset.book_rate:.2f}" if asset.book_rate is not None else None,
            "useful_life_months": asset.useful_life_months,
            "convention": asset.convention,
            "cca_class": cca_json(asset.cca_class),
            "half_year_rule": asset.half_year_rule,
            "aii_flag": asset.aii_flag,
            "immediate_expensing": asset.immediate_expensing,
            "opening_accum_dep": money(asset.opening_accum_dep),
            "accounts": {
                "cost": account_json(kind.cost_account),
                "accumulated": account_json(kind.accum_dep_account),
                "expense": account_json(kind.dep_expense_account),
            },
            "registered_at": asset.registered_at,
            "registered_by": asset.registered_by.name if asset.registered_by else None,
            "bought_before_start": bought_before_start(asset, start),
            "start_date": start.date,
            "can_edit": asset.status != AssetStatus.DISPOSED,
            "can_register": asset.status == AssetStatus.DRAFT,
            "can_delete": asset.status == AssetStatus.DRAFT,
            "can_dispose": asset.status == AssetStatus.REGISTERED,  # I-05-T10
            "created_at": asset.created_at,
        }
    )
    return body


def conflict(error: DjangoValidationError) -> Response:
    """409 ``{code, detail}`` for a refusal of the asset's state."""
    code = ""
    if hasattr(error, "error_dict"):
        first = next(iter(error.error_dict.values()))[0]
        code = first.code or ""
    return Response(
        {"code": code or "assets.asset.refused", "detail": error.messages[0]},
        status=status.HTTP_409_CONFLICT,
    )


def refusal(error: DjangoValidationError) -> Response:
    """409 for state refusals, else raise the 400 field errors."""
    codes = {
        item.code
        for items in getattr(error, "error_dict", {}).values()
        for item in items
        if item.code
    }
    if codes & CONFLICT_CODES:
        return conflict(error)
    raise drf_errors(error) from None


# ---- lookups -------------------------------------------------------------------------------------


def queryset() -> QuerySet[FixedAsset]:
    return FixedAsset.objects.filter(deleted_at__isnull=True).select_related(
        "asset_type",
        "asset_type__cost_account",
        "asset_type__accum_dep_account",
        "asset_type__dep_expense_account",
        "cca_class",
        "source_bill_line__document",
        "source_entry",
        "registered_by",
    )


def one(public_id: Any) -> FixedAsset:
    found = queryset().filter(public_id=public_id).first()
    if found is None:
        raise NotFound
    return found


def lookup(model: Any, ref: Any, field: str, message: str) -> Any:
    if ref is None:
        return None
    found = model.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ValidationError({field: [message]})
    return found


def _int(params: Any, name: str, default: int, low: int, high: int) -> int:
    raw = params.get(name)
    if raw in (None, ""):
        return default
    try:
        return max(low, min(high, int(raw)))
    except ValueError:
        raise ValidationError({name: [_("Use a whole number.")]}) from None


def filtered(params: Any, *, with_status: bool = True) -> QuerySet[FixedAsset]:
    assets = queryset()
    statuses = [s for s in (params.get("status") or "").split(",") if s]
    if statuses and with_status:
        if any(s not in AssetStatus.values for s in statuses):
            raise ValidationError({"status": [_("Use draft, registered or disposed.")]})
        assets = assets.filter(status__in=statuses)
    kind = params.get("asset_type") or ""
    if kind:
        assets = assets.filter(asset_type__public_id=_uuid(kind, "asset_type"))
    class_no = (params.get("cca_class") or "").strip()
    if class_no:
        assets = assets.filter(cca_class__class_no=class_no)
    text = (params.get("q") or "").strip()
    if text:
        assets = assets.filter(
            Q(number__icontains=text)
            | Q(name__icontains=text)
            | Q(serial_number__icontains=text)
            | Q(location__icontains=text)
        )
    ordering = (params.get("ordering") or "number").strip()
    if ordering.lstrip("-") not in ORDERINGS:
        raise ValidationError(
            {"ordering": [_("Order by number, name, cost, purchase_date or in_service_date.")]}
        )
    return assets.order_by(ordering, "pk")


def _uuid(value: str, field: str) -> str:
    import uuid

    try:
        return str(uuid.UUID(str(value)))
    except ValueError:
        raise ValidationError({field: [_("Use an id from the list.")]}) from None


# ---- input ---------------------------------------------------------------------------------------


class AssetWriteSerializer(serializers.Serializer[Any]):
    number = serializers.CharField(max_length=20, allow_blank=True, required=False)
    name = serializers.CharField(max_length=200, allow_blank=True, required=False)
    asset_type = serializers.UUIDField(required=False)
    serial_number = serializers.CharField(max_length=100, allow_blank=True, required=False)
    location = serializers.CharField(max_length=200, allow_blank=True, required=False)
    purchase_date = serializers.DateField(allow_null=True, required=False)
    in_service_date = serializers.DateField(allow_null=True, required=False)
    cost = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    residual_value = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    book_method = serializers.ChoiceField(choices=DepreciationMethod.choices, required=False)
    book_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, allow_null=True, required=False
    )
    useful_life_months = serializers.IntegerField(allow_null=True, required=False, min_value=0)
    convention = serializers.ChoiceField(choices=Convention.choices, required=False)
    #: The CCA class number ("8", "10.1"): the version in force on the in-service date is used.
    cca_class_no = serializers.CharField(max_length=5, allow_blank=True, required=False)
    half_year_rule = serializers.BooleanField(required=False)
    aii_flag = serializers.BooleanField(required=False)
    immediate_expensing = serializers.BooleanField(required=False)
    opening_accum_dep = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)


class AssetCreateSerializer(AssetWriteSerializer):
    #: Register right after saving ("Save and register").
    register = serializers.BooleanField(required=False, default=False)


def apply(asset: FixedAsset, data: dict[str, Any]) -> None:
    """Set the validated ``data`` on the asset (rules run on save)."""
    for name in PLAIN_FIELDS:
        if name in data:
            setattr(asset, name, data[name])
    if data.get("useful_life_months") == 0:
        asset.useful_life_months = None
    if "asset_type" in data:
        asset.asset_type = lookup(
            AssetType, data["asset_type"], "asset_type", _("This asset type doesn't exist.")
        )
    if "cca_class_no" in data:
        number = (data["cca_class_no"] or "").strip()
        if not number:
            asset.cca_class = None
        else:
            day = asset.in_service_date or asset.purchase_date or timezone.localdate()
            found = class_on(number, day)
            if found is None:
                if not CCAClass.objects.filter(class_no=number).exists():
                    raise ValidationError(
                        {"cca_class_no": [_("There is no CCA class %(n)s.") % {"n": number}]}
                    )
                raise ValidationError(
                    {
                        "cca_class_no": [
                            _("Class %(n)s isn't available for property put in service on %(day)s.")
                            % {"n": number, "day": day.isoformat()}
                        ]
                    }
                )
            asset.cca_class = found
            if "half_year_rule" not in data:
                asset.half_year_rule = found.half_year_rule


def explicit_fields(data: dict[str, Any]) -> frozenset[str]:
    names = set(data)
    if "cca_class_no" in names:
        names.add("cca_class")
    return frozenset(names)


def build(data: dict[str, Any], user: Any) -> FixedAsset:
    """An unsaved asset of the active organisation from ``data`` with its type's defaults."""
    asset = FixedAsset(organisation=current_org())
    asset.created_by_id = getattr(user, "pk", None)
    if data.get("asset_type") is None:
        raise ValidationError({"asset_type": [_("Choose the asset type.")]})
    apply(asset, data)
    if asset.in_service_date is None and asset.purchase_date is not None:
        asset.in_service_date = asset.purchase_date
    apply_type_defaults(asset, explicit=explicit_fields(data))
    return asset


# ---- views ---------------------------------------------------------------------------------------


class AssetListView(APIView):
    queryset = FixedAsset._base_manager.none()  # tenant sweep: rows of FixedAsset

    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_list",
        summary="The fixed-asset register, filtered by status (tabs), type, class and search",
        parameters=[
            OpenApiParameter("status", str),
            OpenApiParameter("q", str),
            OpenApiParameter("asset_type", str),
            OpenApiParameter("cca_class", str),
            OpenApiParameter("ordering", str),
            OpenApiParameter("limit", int),
            OpenApiParameter("offset", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        assets = filtered(params)
        limit = _int(params, "limit", DEFAULT_LIMIT, 1, MAX_LIMIT)
        offset = _int(params, "offset", 0, 0, 10**9)
        count = assets.count()
        page = list(assets[offset : offset + limit])
        unfiltered_status = filtered(params, with_status=False)
        counts = dict.fromkeys(AssetStatus.values, 0)
        for row in unfiltered_status.order_by().values("status").annotate(n=Count("pk")):
            counts[row["status"]] = int(row["n"])
        total = assets.order_by().aggregate(total=Sum("cost"))["total"] or Decimal("0")
        return Response(
            {
                "results": [summary(asset) for asset in page],
                "count": count,
                "next_offset": offset + limit if offset + limit < count else None,
                "status_counts": counts,
                "total_cost": money(total),
            }
        )

    @requires_permission(ASSETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_create",
        summary="Add a fixed asset (draft; register: true registers it too)",
        request=AssetCreateSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = AssetCreateSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        then_register = bool(data.pop("register", False))
        with transaction.atomic():
            asset = build(data, request.user)
            try:
                asset.save()
                if then_register:
                    asset = register_asset(asset, request.user)
            except DjangoValidationError as error:
                transaction.set_rollback(True)
                return refusal(error)
        return Response(detail(one(asset.public_id)), status=201)


class RegisterOverviewView(APIView):
    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_overview",
        summary="The register's first-open state: start date (conversion date), no setup needed",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        live = FixedAsset.objects.filter(deleted_at__isnull=True)
        counts = {s: live.filter(status=s).count() for s in AssetStatus.values}
        return Response(
            {
                **register_state(current_org()),
                "status_counts": counts,
                "empty": not any(counts.values()),
                "asset_types": AssetType.objects.filter(deleted_at__isnull=True).count(),
            }
        )


class ReconciliationView(APIView):
    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_reconciliation",
        summary="Register ↔ general ledger by asset type at a date (cost, accumulated)",
        parameters=[OpenApiParameter("as_of", OpenApiTypes.DATE)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .reconciliation import reconcile, reconciliation_json

        raw = request.query_params.get("as_of") or ""
        try:
            as_of = dt.date.fromisoformat(raw) if raw else timezone.localdate()
        except ValueError:
            raise ValidationError({"as_of": [_("Use a date like 2026-12-31.")]}) from None
        return Response(reconciliation_json(reconcile(current_org(), as_of)))


class PreviewSerializer(AssetWriteSerializer):
    #: Preview changes to this saved asset (its values, then the ones sent).
    id = serializers.UUIDField(required=False)


class SchedulePreviewView(APIView):
    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_schedule_preview",
        summary="Five-year book and CCA preview of unsaved asset values (nothing is saved)",
        request=PreviewSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = PreviewSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        base = data.pop("id", None)
        if base is not None:
            asset = one(base)
            apply(asset, data)
            if "asset_type" in data or "cca_class_no" in data:
                apply_type_defaults(asset, explicit=explicit_fields(data) | {"book_method"})
        else:
            asset = build(data, request.user)
        return Response(preview_json(asset_preview(asset)))


class AssetDetailView(APIView):
    queryset = FixedAsset._base_manager.none()

    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="assets_retrieve", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(detail(one(public_id)))

    @requires_permission(ASSETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_update",
        summary="Edit an asset (a registered asset keeps the registration rules)",
        request=AssetWriteSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        from .links import check_source

        incoming = AssetWriteSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        with transaction.atomic():
            asset = FixedAsset.objects.select_for_update().get(pk=one(public_id).pk)
            try:
                if asset.status == AssetStatus.DISPOSED:
                    raise AssetsError.on(
                        "status",
                        _("%(asset)s is disposed: its record is read-only.") % {"asset": asset},
                        "assets.asset.read_only",
                    )
                apply(asset, data)
                if "asset_type" in data and asset.is_draft:
                    apply_type_defaults(asset, explicit=explicit_fields(data) | {"book_method"})
                if not asset.is_draft:
                    check_source(asset)
                asset.save()
            except DjangoValidationError as error:
                transaction.set_rollback(True)
                return refusal(error)
        return Response(detail(one(public_id)))

    @requires_permission(ASSETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_destroy",
        summary="Delete a draft asset",
        responses={204: None, 409: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        asset = one(public_id)
        if not asset.is_draft:
            return conflict(
                AssetsError.on(
                    "status",
                    _("%(asset)s is in the register: only a draft is deleted.") % {"asset": asset},
                    "assets.asset.not_deletable",
                )
            )
        asset.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class RegisterSerializer(serializers.Serializer[Any]):
    bill_line = serializers.UUIDField(required=False, allow_null=True)
    journal_entry = serializers.UUIDField(required=False, allow_null=True)
    line_id = serializers.IntegerField(required=False, allow_null=True)


class AssetRegisterView(APIView):
    queryset = FixedAsset._base_manager.none()

    @requires_permission(ASSETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_register",
        summary="Register a draft asset (posts nothing), linked to its bill or journal line",
        request=RegisterSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.ledger.models import JournalEntry
        from numo9.purchases.models import BillLine

        incoming = RegisterSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        asset = one(public_id)
        line = None
        if data.get("bill_line"):
            line = BillLine.objects.filter(public_id=data["bill_line"]).first()
            if line is None:
                raise ValidationError({"bill_line": [_("That bill line doesn't exist.")]})
        entry = None
        if data.get("journal_entry"):
            entry = JournalEntry.objects.filter(public_id=data["journal_entry"]).first()
            if entry is None:
                raise ValidationError({"journal_entry": [_("That journal doesn't exist.")]})
        try:
            done = register_asset(
                asset,
                request.user,
                bill_line=line,
                journal_entry=entry,
                line_id=data.get("line_id"),
            )
        except DjangoValidationError as error:
            return refusal(error)
        return Response(detail(one(done.public_id)))


class AssetScheduleView(APIView):
    queryset = FixedAsset._base_manager.none()

    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_schedule",
        summary="The asset's five-year book amortization and CCA schedule",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(preview_json(asset_preview(one(public_id))))


class SplitSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200, allow_blank=True, required=False, default="")
    cost = serializers.DecimalField(
        max_digits=18, decimal_places=2, required=False, allow_null=True
    )
    serial_number = serializers.CharField(
        max_length=100, allow_blank=True, required=False, default=""
    )
    location = serializers.CharField(max_length=200, allow_blank=True, required=False, default="")


class FromBillLineSerializer(serializers.Serializer[Any]):
    bill_line = serializers.UUIDField()
    count = serializers.IntegerField(required=False, default=1, min_value=1)
    splits = SplitSerializer(many=True, required=False)
    asset_type = serializers.UUIDField(required=False, allow_null=True)
    register = serializers.BooleanField(required=False, default=False)


class FromBillLineView(APIView):
    @requires_permission(ASSETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_from_bill_line",
        summary="Create assets from a posted bill line — one, or split into N",
        request=FromBillLineSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.purchases.models import BillLine

        from .from_bill import Split, create_from_bill_line

        incoming = FromBillLineSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        line = BillLine.objects.filter(public_id=data["bill_line"]).first()
        if line is None:
            raise ValidationError({"bill_line": [_("That bill line doesn't exist.")]})
        kind = lookup(
            AssetType, data.get("asset_type"), "asset_type", _("This asset type doesn't exist.")
        )
        splits = [
            Split(
                name=s.get("name", ""),
                cost=s.get("cost"),
                serial_number=s.get("serial_number", ""),
                location=s.get("location", ""),
            )
            for s in data.get("splits") or []
        ]
        try:
            created = create_from_bill_line(
                line,
                request.user,
                splits=splits,
                count=data["count"],
                asset_type=kind,
                register=data["register"],
            )
        except DjangoValidationError as error:
            return refusal(error)
        return Response({"results": [summary(one(a.public_id)) for a in created]}, status=201)


class FromDocumentSerializer(AssetWriteSerializer):
    document = serializers.UUIDField()


class FromDocumentView(APIView):
    @requires_permission(ASSETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_from_document",
        summary="Create a draft asset from an inbox document (the file is attached)",
        request=FromDocumentSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.files.models import Document

        from .from_document import create_from_document

        incoming = FromDocumentSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        document = Document.objects.filter(
            public_id=data.pop("document"), deleted_at__isnull=True
        ).first()
        if document is None:
            raise ValidationError({"document": [_("That document doesn't exist.")]})
        values: dict[str, Any] = {k: v for k, v in data.items() if k in PLAIN_FIELDS}
        if values.get("useful_life_months") == 0:
            values["useful_life_months"] = None
        if data.get("asset_type"):
            values["asset_type"] = lookup(
                AssetType, data["asset_type"], "asset_type", _("This asset type doesn't exist.")
            )
        if data.get("cca_class_no"):
            probe = FixedAsset(organisation=current_org())
            probe.in_service_date = values.get("in_service_date") or values.get("purchase_date")
            apply(probe, {"cca_class_no": data["cca_class_no"]})
            values["cca_class"] = probe.cca_class
        try:
            asset = create_from_document(document, request.user, values)
        except DjangoValidationError as error:
            return refusal(error)
        return Response(detail(one(asset.public_id)), status=201)


class BillLinksView(APIView):
    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_bill_links",
        summary="Per bill line: coded to an asset type's cost account, left to allocate, assets",
        parameters=[OpenApiParameter("bill", str, required=True)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.purchases.models import Bill

        from .creation import type_for_account
        from .from_bill import remaining_cost
        from .links import LINKABLE_BILL_STATUSES

        ref = request.query_params.get("bill") or ""
        bill = Bill.objects.filter(public_id=_uuid(ref, "bill"), deleted_at__isnull=True).first()
        if bill is None:
            raise NotFound
        posted = bill.status in LINKABLE_BILL_STATUSES
        lines = []
        for line in bill.lines.select_related("account").order_by("position", "pk"):
            kind = type_for_account(line.account) if line.account_id else None
            assets = [
                summary(a) for a in queryset().filter(source_bill_line=line).order_by("number")
            ]
            lines.append(
                {
                    "line": str(line.public_id),
                    "position": line.position,
                    "asset_account": kind is not None,
                    "asset_type": (
                        {"id": str(kind.public_id), "name": kind.name} if kind else None
                    ),
                    "remaining": money(remaining_cost(line)) if kind and posted else None,
                    "assets": assets,
                }
            )
        return Response({"bill": str(bill.public_id), "posted": posted, "lines": lines})
