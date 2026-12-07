"""Items (W-01-T14, H-01): list, read, create, change — through the web app's item service.

Services and untracked goods belong to Accounting (``accounting:read`` / ``accounting:write``,
features ``accounting.items_basic.*``); **tracked stock** also needs the Inventory product and
the ``inventory:read`` / ``inventory:write`` scope, exactly as the web app needs
``inventory.items.*`` for them. A list without that access leaves tracked items out (and
``type=tracked`` is refused with the 403 / 402 of the missing scope or product).

Writes call ``numo9.items.api.save`` (the same rules, account provisioning and locks as the
editor): a tracked item without inventory / COGS accounts answers 400
``inventory.item.accounts_needed`` with the accounts Numo9 would create — resend with
``provision_accounts: true`` to create them; a type, base-unit or tracking change refused by its
lock answers 409 with the lock's code. ``PATCH`` honours ``If-Match``.
"""

from __future__ import annotations

from typing import Any

from django.db.models import Q, QuerySet
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import require_feature, requires_feature
from numo9.items.api import INVENTORY_READ, INVENTORY_WRITE, ItemWriteSerializer, save
from numo9.items.models import Item, ItemStatus, ItemType, TrackingMode
from numo9.items.permissions import ITEMS_MANAGE, ITEMS_VIEW
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from ..errors import problem_response
from ..pagination import Filters, paginate
from ..permissions_drf import ensure_scope, has_scope
from ..views import PublicAPIView
from .base import check_if_match, etag_of, list_parameters, money, one, page_of

READ, WRITE = "accounting.items_basic.read", "accounting.items_basic.write"
SCOPES = {"GET": "accounting:read", "POST": "accounting:write", "PATCH": "accounting:write"}
FILTERS = Filters(
    statuses={"active": Q(status=ItemStatus.ACTIVE), "archived": Q(status=ItemStatus.ARCHIVED)}
)


class ItemSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    type = serializers.ChoiceField(choices=ItemType.choices)
    sku = serializers.CharField(allow_null=True, allow_blank=True)
    barcode = serializers.CharField(allow_null=True, allow_blank=True)
    category_id = serializers.UUIDField(allow_null=True)
    sales_price = serializers.CharField(allow_null=True)
    purchase_price = serializers.CharField(allow_null=True)
    is_sold = serializers.BooleanField()
    is_purchased = serializers.BooleanField()
    status = serializers.ChoiceField(choices=ItemStatus.choices)
    tracking_mode = serializers.ChoiceField(choices=TrackingMode.choices)
    sales_account_id = serializers.UUIDField(allow_null=True)
    purchase_account_id = serializers.UUIDField(allow_null=True)
    inventory_account_id = serializers.UUIDField(allow_null=True)
    cogs_account_id = serializers.UUIDField(allow_null=True)
    sales_tax_code = serializers.CharField(allow_blank=True)
    purchase_tax_code = serializers.CharField(allow_blank=True)
    quantity_precision = serializers.IntegerField()
    custom_fields = serializers.DictField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class ItemInSerializer(ItemWriteSerializer):
    """The web app's item fields (accounts, tax codes, units and category by id)."""


def _ref(obj: Any) -> str | None:
    return str(obj.public_id) if obj is not None else None


def item_body(item: Item) -> dict[str, Any]:
    return {
        "id": str(item.public_id),
        "code": item.code,
        "name": item.name,
        "description": item.description,
        "type": item.type,
        "sku": item.sku,
        "barcode": item.barcode,
        "category_id": _ref(item.category),
        "sales_price": money(item.sales_price),
        "purchase_price": money(item.purchase_price),
        "is_sold": item.is_sold,
        "is_purchased": item.is_purchased,
        "status": item.status,
        "tracking_mode": item.tracking_mode,
        "sales_account_id": _ref(item.sales_account),
        "purchase_account_id": _ref(item.purchase_account),
        "inventory_account_id": _ref(item.inventory_account),
        "cogs_account_id": _ref(item.cogs_account),
        "sales_tax_code": item.sales_tax_key or "",
        "purchase_tax_code": item.purchase_tax_key or "",
        "quantity_precision": item.quantity_precision,
        "custom_fields": item.custom_fields,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def _rows() -> QuerySet[Item]:
    return Item.objects.filter(deleted_at__isnull=True).select_related(
        "category", "sales_account", "purchase_account", "inventory_account", "cogs_account"
    )


def _tracked_access(request: Request, write: bool = False) -> None:
    ensure_scope(request, "inventory:write" if write else "inventory:read")
    require_feature(INVENTORY_WRITE if write else INVENTORY_READ)


def _respond(item: Item, status: int = 200) -> Response:
    fresh = one(_rows(), item.public_id)
    response = Response(item_body(fresh), status=status)
    response["ETag"] = etag_of(fresh)
    return response


def _saved(request: Request, item: Item, data: dict[str, Any], status: int) -> Response:
    if data.get("type") == ItemType.TRACKED or item.type == ItemType.TRACKED:
        _tracked_access(request, write=True)
    outcome = save(item, data, request.user)
    if isinstance(outcome, Response):  # the service's 400 accounts_needed / 409 locks
        payload = dict(outcome.data or {})
        code = str(payload.pop("code", "invalid"))
        detail = str(payload.pop("detail", ""))
        return problem_response(outcome.status_code, code, detail, request, **payload)
    return _respond(outcome, status)


class ItemList(PublicAPIView):
    queryset = Item._base_manager.none()
    required_scope = SCOPES

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="items_list",
        summary="Items (tracked stock only with inventory:read and the Inventory product)",
        parameters=[
            *list_parameters(["active", "archived"]),
            OpenApiParameter("type", str, enum=list(ItemType.values)),
        ],
        responses={200: page_of(ItemSerializer, "Item")},
        tags=["Items"],
    )
    def get(self, request: Request) -> Response:
        rows = _rows()
        extra: dict[str, Any] = {}
        kind = request.query_params.get("type")
        if kind:
            if kind not in ItemType.values:
                raise ValidationError({"type": [_("Use tracked, untracked or service.")]})
            if kind == ItemType.TRACKED:
                _tracked_access(request)
            rows = rows.filter(type=kind)
            extra["type"] = kind
        elif not (has_scope(request, "inventory:read") and _allows(INVENTORY_READ)):
            rows = rows.exclude(type=ItemType.TRACKED)
            extra["tracked"] = "hidden"
        return paginate(request, rows, item_body, FILTERS, extra)

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="items_create",
        summary="Add an item",
        request=ItemInSerializer,
        responses={201: ItemSerializer},
        tags=["Items"],
    )
    def post(self, request: Request) -> Response:
        incoming = ItemInSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        missing = {
            f: [_("Give the item a code.") if f == "code" else _("Give the item a name.")]
            for f in ("code", "name")
            if not (data.get(f) or "").strip()
        }
        if missing:
            raise ValidationError(missing)
        item = Item(organisation=current_org())
        item.created_by_id = getattr(request.user, "pk", None)
        return _saved(request, item, data, 201)


def _allows(key: str) -> bool:
    from numo9.catalogue.entitlements import get_resolver

    return bool(get_resolver().allows(current_org(), key))


class ItemDetail(PublicAPIView):
    queryset = Item._base_manager.none()
    required_scope = SCOPES

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="items_get",
        summary="One item",
        responses={200: ItemSerializer},
        tags=["Items"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        item = one(_rows(), public_id)
        if item.type == ItemType.TRACKED:
            _tracked_access(request)
        return _respond(item)

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="items_update",
        summary="Change an item (only the fields sent)",
        request=ItemInSerializer,
        responses={200: ItemSerializer},
        parameters=[OpenApiParameter("If-Match", str, location=OpenApiParameter.HEADER)],
        tags=["Items"],
    )
    def patch(self, request: Request, public_id: Any) -> Response:
        item = one(_rows(), public_id)
        check_if_match(request, etag_of(item))
        incoming = ItemInSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        return _saved(request, item, dict(incoming.validated_data), 200)
