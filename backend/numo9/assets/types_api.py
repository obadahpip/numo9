"""Asset types and CCA classes API (I-01-T14), under ``/api/v1/o/<org>/``.

- ``GET asset-types`` — the organisation's asset types with their three accounts, book and CCA
  defaults, how many live assets use each and ``starting`` — the published depreciation
  template's row a new asset of the type starts from today (I-04-T06), or null;
  ``POST asset-types`` — add one (account-type rules of I-01-T04 as named field errors).
- ``GET`` / ``PATCH`` / ``DELETE asset-types/<id>`` — a type with assets can't be deleted
  (409 ``assets.asset_type.in_use``).
- ``GET cca-classes`` — the Schedule II classes (platform data): by default the versions in
  force on ``on`` (a date; today when absent — the picker passes the in-service date, so an
  expired class isn't offered for a later date), ``all=true`` for every version; ``q`` searches
  the number and the description.

Features ``accounting.fixed_assets.read`` / ``.write``; permissions ``assets.view`` /
``assets.manage``.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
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

from .api import READ, WRITE, account_json, cca_json
from .models import AssetType, CCAClass, DepreciationMethod, FixedAsset
from .permissions import ASSETS_MANAGE, ASSETS_VIEW

ACCOUNT_FIELDS = ("cost_account", "accum_dep_account", "dep_expense_account")


def type_json(kind: AssetType, in_use: int | None = None) -> dict[str, Any]:
    if in_use is None:
        in_use = FixedAsset.objects.filter(asset_type=kind, deleted_at__isnull=True).count()
    return {
        "id": str(kind.public_id),
        "name": kind.name,
        "cost_account": account_json(kind.cost_account),
        "accum_dep_account": account_json(kind.accum_dep_account),
        "dep_expense_account": account_json(kind.dep_expense_account),
        "default_book_method": kind.default_book_method,
        "default_book_rate": (
            f"{kind.default_book_rate:.2f}" if kind.default_book_rate is not None else None
        ),
        "default_useful_life_months": kind.default_useful_life_months,
        "default_cca_class_no": kind.default_cca_class_no,
        "template_key": kind.template_key,
        "assets": in_use,
    }


def starting_json(kind: AssetType, on: dt.date) -> dict[str, Any] | None:
    """The published depreciation template's row a new asset of the type starts from today
    (I-04-T06; organisation, then practice) — the new-asset form prefills it — or None when the
    type's own defaults apply."""
    from .templates import resolve

    found = resolve(current_org(), kind, on)
    if found is None:
        return None
    row = found.row
    return {
        "book_method": row.book_method,
        "book_rate": f"{row.rate:.2f}" if row.rate is not None else None,
        "useful_life_months": row.life_months,
        "convention": row.convention,
        "residual_pct": f"{row.residual_pct:.2f}",
        "cca_class_no": row.cca_class_no,
        "half_year_rule": row.half_year_rule,
        "template": {
            "id": str(found.version.public_id),
            "level": found.level,
            "tax_year": found.version.tax_year,
            "number": found.version.number,
        },
    }


def _types() -> Any:
    return AssetType.objects.filter(deleted_at__isnull=True).select_related(*ACCOUNT_FIELDS)


def _one(public_id: Any) -> AssetType:
    found: AssetType | None = _types().filter(public_id=public_id).first()
    if found is None:
        raise NotFound
    return found


class AssetTypeSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=120, required=False)
    cost_account = serializers.UUIDField(required=False)
    accum_dep_account = serializers.UUIDField(required=False)
    dep_expense_account = serializers.UUIDField(required=False)
    default_book_method = serializers.ChoiceField(
        choices=DepreciationMethod.choices, required=False
    )
    default_book_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, allow_null=True, required=False
    )
    default_useful_life_months = serializers.IntegerField(
        allow_null=True, required=False, min_value=0
    )
    default_cca_class_no = serializers.CharField(max_length=5, allow_blank=True, required=False)


def _apply(kind: AssetType, data: dict[str, Any]) -> None:
    from numo9.ledger.models import Account

    for name in (
        "name",
        "default_book_method",
        "default_book_rate",
        "default_useful_life_months",
        "default_cca_class_no",
    ):
        if name in data:
            setattr(kind, name, data[name])
    if data.get("default_useful_life_months") == 0:
        kind.default_useful_life_months = None
    for name in ACCOUNT_FIELDS:
        if name in data:
            account = Account.objects.filter(public_id=data[name], deleted_at__isnull=True).first()
            if account is None:
                raise ValidationError({name: [_("That account doesn't exist.")]})
            setattr(kind, name, account)


class AssetTypeListView(APIView):
    queryset = AssetType._base_manager.none()  # tenant sweep: rows of AssetType

    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="asset_types_list",
        summary="Asset types with their accounts and defaults",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        on = timezone.localdate()
        return Response(
            {
                "results": [
                    {**type_json(kind), "starting": starting_json(kind, on)}
                    for kind in _types().order_by("name")
                ]
            }
        )

    @requires_permission(ASSETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="asset_types_create",
        summary="Add an asset type (cost, accumulated and expense accounts, defaults)",
        request=AssetTypeSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = AssetTypeSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        kind = AssetType(organisation=current_org())
        kind.created_by_id = request.user.pk
        _apply(kind, dict(incoming.validated_data))
        try:
            kind.save()
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(type_json(_one(kind.public_id), 0), status=201)


class AssetTypeDetailView(APIView):
    queryset = AssetType._base_manager.none()

    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="asset_types_retrieve", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(type_json(_one(public_id)))

    @requires_permission(ASSETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="asset_types_update",
        request=AssetTypeSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        incoming = AssetTypeSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        kind = _one(public_id)
        _apply(kind, dict(incoming.validated_data))
        try:
            kind.save()
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(type_json(_one(public_id)))

    @requires_permission(ASSETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="asset_types_destroy",
        summary="Delete an asset type no asset uses",
        responses={204: None, 409: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        kind = _one(public_id)
        if FixedAsset.objects.filter(asset_type=kind, deleted_at__isnull=True).exists():
            return Response(
                {
                    "code": "assets.asset_type.in_use",
                    "detail": _("%(type)s has assets: move them to another type first.")
                    % {"type": kind.name},
                },
                status=status.HTTP_409_CONFLICT,
            )
        kind.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CCAClassListView(APIView):
    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="cca_classes_list",
        summary="Schedule II CCA classes in force on a date (or every version)",
        parameters=[
            OpenApiParameter("on", OpenApiTypes.DATE),
            OpenApiParameter("all", bool),
            OpenApiParameter("q", str),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        classes = CCAClass.objects.all()
        if (params.get("all") or "").lower() not in ("1", "true"):
            raw = params.get("on") or ""
            try:
                day = dt.date.fromisoformat(raw) if raw else timezone.localdate()
            except ValueError:
                raise ValidationError({"on": [_("Use a date like 2026-07-01.")]}) from None
            classes = classes.on(day)
        text = (params.get("q") or "").strip()
        if text:
            number = text.lower().removeprefix("class").strip()
            if re.match(r"^[0-9]{1,2}(\.[0-9]{0,2})?$", number):
                # "8" → Class 8; "10" → 10 and 10.1; "10.1" → 10.1.
                classes = classes.filter(
                    Q(class_no=number.rstrip(".")) | Q(class_no__startswith=f"{number}.")
                    if "." not in number
                    else Q(class_no__startswith=number)
                )
            else:
                classes = classes.filter(description__icontains=text)
        return Response({"results": [cca_json(cca) for cca in classes]})
