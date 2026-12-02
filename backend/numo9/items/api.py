"""Items API (H-01-T10), under ``/api/v1/o/<org>/inventory/``.

- ``GET inventory/items`` — the catalog: filters ``type`` (tracked / untracked / service, comma
  list), ``category`` (a category id: the category and its subtree; ``none`` = no category),
  ``status`` (``active`` default, ``archived``, ``all``), ``q`` (name, description, code, SKU,
  barcode — exact code / SKU / barcode first), ``sold`` / ``purchased`` (true / false: the sales
  and purchase pickers), ``ordering`` (``code``, ``name``, ``sales_price``, ``updated_at``, with
  ``-``); pages of ``limit`` (1–200, 50) from ``offset``. Each row carries the stock and margin
  badges (``on_hand`` of tracked stock over every location, H-03-T12, null otherwise;
  ``low_stock``: how many locations are below their reorder point, H-07-T12; ``margin_pct``
  from the base price and cost).
- ``POST inventory/items`` — add an item. A **tracked** item without inventory / COGS accounts
  takes the organisation's (``numo9.items.provisioning``); when one would have to be created the
  answer is 400 ``inventory.item.accounts_needed`` with the preview, and the client confirms with
  ``provision_accounts: true`` (the accounts are created, audited, then the item).
- ``GET inventory/items/account-preview`` — that preview (the editor's card).
- ``GET`` / ``PATCH inventory/items/<id>`` — every field, with the units (H-02: ``base_unit``,
  ``purchase_unit``, ``sales_unit`` as unit ids, ``quantity_precision``; ``base_unit_locked`` says
  why the base unit can't change, else null); ``tracking_mode`` none / batch / serial (H-06-T02,
  tracked stock only; ``tracking_locked`` says why it can't change, else null);
  ``POST …/archive`` / ``…/restore``.

Rules are the model's (H-01-T02…T09); refusals keep DRF's ``{field: [messages]}`` shape with the
rule codes, except the type lock (H-01-T09), which answers **409** ``inventory.item.type_locked``
with the message, the base-unit lock (H-02-T09): **409** ``inventory.item.base_unit_locked``, and
the tracking lock (H-06-T02): **409** ``inventory.item.tracking_locked``.

Features: ``accounting.items_basic.read`` / ``.write`` for every method (services and untracked
goods are part of Accounting); **tracked stock** needs ``inventory.items.read`` / ``.write`` too —
listing type=tracked, reading a tracked item, or creating / editing one answers 402 without the
Inventory product. Permissions ``inventory.items.view`` / ``.manage``. Tenant sweep factory
``items.Item``.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Case, IntegerField, Q, QuerySet, Value, When
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import require_feature, requires_feature
from numo9.catalogue.entitlements import get_resolver
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import provisioning
from .guards import BaseUnitLocked, ItemTypeLocked, TrackingLocked
from .images import ImageRefused, clear_image, image_urls, set_image
from .models import Item, ItemCategory, ItemStatus, ItemType, TrackingMode
from .permissions import ITEMS_MANAGE, ITEMS_VIEW

READ = "accounting.items_basic.read"
WRITE = "accounting.items_basic.write"
INVENTORY_READ = "inventory.items.read"
INVENTORY_WRITE = "inventory.items.write"
MAX_LIMIT, DEFAULT_LIMIT = 200, 50

ITEM_FIELDS = (
    "code",
    "name",
    "description",
    "type",
    "sku",
    "barcode",
    "sales_price",
    "purchase_price",
    "is_sold",
    "is_purchased",
    "custom_fields",
    "quantity_precision",
    "tracking_mode",
)
#: The item's units (H-02): public ids of units of the organisation.
UNIT_FIELDS = ("base_unit", "purchase_unit", "sales_unit")
ACCOUNT_FIELDS = ("sales_account", "purchase_account", "inventory_account", "cogs_account")
TAX_FIELDS = ("sales_tax_code", "purchase_tax_code")
ORDERINGS = ("code", "name", "sales_price", "updated_at")


def inventory_included() -> bool:
    return bool(get_resolver().allows(current_org(), INVENTORY_READ))


# ---- output --------------------------------------------------------------------------------------


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.4f}"


def _account(account: Any) -> dict[str, Any] | None:
    if account is None:
        return None
    return {"id": str(account.public_id), "code": account.code, "name": account.name}


def _tax_code(code: Any) -> dict[str, Any] | None:
    if code is None:
        return None
    return {
        "id": str(code.public_id),
        "code": code.code,
        "name": code.name,
        "effective_to": code.effective_to,
    }


def _unit(unit: Any) -> dict[str, Any] | None:
    if unit is None:
        return None
    return {"id": str(unit.public_id), "code": unit.code, "name": unit.name}


def _category(category: ItemCategory | None) -> dict[str, Any] | None:
    if category is None:
        return None
    return {"id": str(category.public_id), "name": category.name, "depth": category.depth}


def margin_pct(item: Item) -> str | None:
    """Gross margin on the base price and cost, in % (1 dp); None when either is missing."""
    price, cost = item.sales_price, item.purchase_price
    if price is None or cost is None or price <= 0:
        return None
    return f"{((price - cost) / price * 100).quantize(Decimal('0.1'))}"


def stock_on_hand(item: Item) -> str | None:
    """Tracked stock's on hand over every location ("0" before any movement); None otherwise."""
    if item.type != ItemType.TRACKED:
        return None
    if hasattr(item, "stock_on_hand"):
        total = item.stock_on_hand
    else:
        from django.db.models import Sum

        from numo9.inventory.models import StockLevel

        total = StockLevel._base_manager.filter(item_id=item.pk).aggregate(t=Sum("qty_on_hand"))[
            "t"
        ]
    return f"{Decimal(total or 0).normalize():f}"


def low_stock(item: Item) -> int | None:
    """Tracked stock: how many locations are below their reorder point (open low-stock alerts,
    H-07-T12); None otherwise."""
    if item.type != ItemType.TRACKED:
        return None
    if hasattr(item, "low_stock_count"):
        return int(item.low_stock_count or 0)
    from numo9.inventory.models import AlertStatus, LowStockAlert

    return int(LowStockAlert._base_manager.filter(item_id=item.pk, status=AlertStatus.OPEN).count())


def summary(item: Item) -> dict[str, Any]:
    return {
        "id": str(item.public_id),
        "code": item.code,
        "name": item.name,
        "type": item.type,
        "sku": item.sku,
        "barcode": item.barcode,
        "category": _category(item.category),
        "sales_price": _money(item.sales_price),
        "purchase_price": _money(item.purchase_price),
        "is_sold": item.is_sold,
        "is_purchased": item.is_purchased,
        "status": item.status,
        "tracking_mode": item.tracking_mode,
        "archived": item.is_archived,
        # Badges: on hand over every location for tracked stock (H-03-T12); the base margin.
        "on_hand": stock_on_hand(item),
        # H-07-T12: locations below their reorder point (the low-stock badge).
        "low_stock": low_stock(item),
        "margin_pct": margin_pct(item),
        "image": str(item.image.public_id) if item.image is not None else None,
        "thumbnail": _thumbnail(item),
        "updated_at": item.updated_at,
    }


def _thumbnail(item: Item) -> str | None:
    """The 64 px thumbnail's signed URL (H-01-T13); the key's prefix was checked when set."""
    from numo9.files import storage

    from .images import thumbnail_key

    document = item.image
    if document is None or not document.is_clean:
        return None
    return storage.signed_key_url(
        thumbnail_key(document, 64), name=f"{item.code}-64.jpg", mime="image/jpeg"
    ).url


def detail(item: Item) -> dict[str, Any]:
    body = summary(item)
    body["description"] = item.description
    for field in ACCOUNT_FIELDS:
        body[field] = _account(getattr(item, field))
    for field in TAX_FIELDS:
        body[field] = _tax_code(getattr(item, field))
    body["sales_tax_key"] = item.sales_tax_key
    body["purchase_tax_key"] = item.purchase_tax_key
    body["custom_fields"] = item.custom_fields
    for field in UNIT_FIELDS:
        body[field] = _unit(getattr(item, field))
    body["quantity_precision"] = item.quantity_precision
    from .guards import base_unit_lock

    body["base_unit_locked"] = base_unit_lock(item)
    from .guards import tracking_lock

    body["tracking_locked"] = tracking_lock(item)
    body["image_urls"] = image_urls(item)
    body["archived_at"] = item.archived_at
    body["created_at"] = item.created_at
    category = item.category
    body["category_path"] = (
        [
            {"id": str(c.public_id), "name": c.name}
            for c in ItemCategory.objects.filter(
                public_id__in=category.ancestor_public_ids()
            ).order_by("depth")
        ]
        + [{"id": str(category.public_id), "name": category.name}]
        if category is not None
        else []
    )
    return body


def _queryset() -> QuerySet[Item]:
    from django.db.models import Count, IntegerField, OuterRef, Subquery, Sum

    from numo9.inventory.models import AlertStatus, LowStockAlert, StockLevel

    # The stock badge (H-03-T12): on hand over every location, from the cached levels.
    on_hand = (
        StockLevel._base_manager.filter(item_id=OuterRef("pk"))
        .values("item_id")
        .annotate(total=Sum("qty_on_hand"))
        .values("total")
    )
    rows: QuerySet[Item] = (
        Item.objects.filter(deleted_at__isnull=True)
        .select_related("category", "image", "base_unit", "purchase_unit", "sales_unit")
        .annotate(stock_on_hand=Subquery(on_hand))
        .annotate(
            low_stock_count=Subquery(
                LowStockAlert._base_manager.filter(item_id=OuterRef("pk"), status=AlertStatus.OPEN)
                .values("item_id")
                .annotate(n=Count("pk"))
                .values("n"),
                output_field=IntegerField(),
            )
        )
    )
    return rows


def _one(public_id: Any) -> Item:
    found = (
        _queryset().select_related(*ACCOUNT_FIELDS, *TAX_FIELDS).filter(public_id=public_id).first()
    )
    if found is None:
        raise NotFound
    return found


# ---- filters ---------------------------------------------------------------------------------


def _int(params: Any, name: str, default: int, low: int, high: int) -> int:
    raw = params.get(name)
    if raw in (None, ""):
        return default
    try:
        return max(low, min(high, int(raw)))
    except ValueError:
        raise ValidationError({name: [_("Use a whole number.")]}) from None


def _bool(params: Any, name: str) -> bool | None:
    raw = (params.get(name) or "").strip().lower()
    if raw in ("", "any"):
        return None
    if raw in ("true", "1", "yes"):
        return True
    if raw in ("false", "0", "no"):
        return False
    raise ValidationError({name: [_("Use true or false.")]})


def filtered(params: Any) -> QuerySet[Item]:
    """The items matching the list filters (shared with the export, H-01-T21)."""
    items = _queryset()
    types = [t for t in (params.get("type") or "").split(",") if t]
    if types:
        unknown = [t for t in types if t not in ItemType.values]
        if unknown:
            raise ValidationError({"type": [_("Use tracked, untracked or service.")]})
        if ItemType.TRACKED in types:
            require_feature(INVENTORY_READ)
        items = items.filter(type__in=types)
    category = (params.get("category") or "").strip()
    if category == "none":
        items = items.filter(category__isnull=True)
    elif category:
        found = ItemCategory.objects.filter(public_id=_uuid(category, "category")).first()
        if found is None:
            raise ValidationError({"category": [_("This category doesn't exist.")]})
        items = items.filter(category__path__startswith=found.path)
    wanted = params.get("status", ItemStatus.ACTIVE)
    if wanted in (ItemStatus.ACTIVE, ItemStatus.ARCHIVED):
        items = items.filter(status=wanted)
    elif wanted != "all":
        raise ValidationError({"status": [_("Use active, archived or all.")]})
    for name, field in (("sold", "is_sold"), ("purchased", "is_purchased")):
        value = _bool(params, name)
        if value is not None:
            items = items.filter(**{field: value})
    text = (params.get("q") or "").strip()
    order: list[Any] = []
    if text:
        compact = "".join(text.split())
        exact = Q(code__iexact=text) | Q(sku__iexact=text) | Q(barcode=compact)
        items = items.filter(
            exact
            | Q(name__icontains=text)
            | Q(description__icontains=text)
            | Q(code__istartswith=text)
            | Q(sku__istartswith=text)
            | Q(barcode__startswith=compact)
        ).annotate(
            exact_match=Case(
                When(exact, then=Value(0)), default=Value(1), output_field=IntegerField()
            )
        )
        order.append("exact_match")
    ordering = (params.get("ordering") or "code").strip()
    if ordering.lstrip("-") not in ORDERINGS:
        raise ValidationError({"ordering": [_("Order by code, name, sales_price or updated_at.")]})
    return items.order_by(*order, ordering, "pk")


def _uuid(value: str, field: str) -> str:
    import uuid

    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise ValidationError({field: [_("This record doesn't exist.")]}) from None


# ---- input ---------------------------------------------------------------------------------------


class ItemWriteSerializer(serializers.Serializer[Any]):
    code = serializers.CharField(max_length=40, required=False)
    name = serializers.CharField(max_length=200, required=False)
    description = serializers.CharField(allow_blank=True, required=False)
    type = serializers.ChoiceField(choices=ItemType.choices, required=False)
    sku = serializers.CharField(max_length=64, allow_blank=True, allow_null=True, required=False)
    barcode = serializers.CharField(
        max_length=64, allow_blank=True, allow_null=True, required=False
    )
    category = serializers.UUIDField(allow_null=True, required=False)
    sales_price = serializers.DecimalField(
        max_digits=18, decimal_places=4, allow_null=True, required=False
    )
    purchase_price = serializers.DecimalField(
        max_digits=18, decimal_places=4, allow_null=True, required=False
    )
    sales_account = serializers.UUIDField(allow_null=True, required=False)
    purchase_account = serializers.UUIDField(allow_null=True, required=False)
    inventory_account = serializers.UUIDField(allow_null=True, required=False)
    cogs_account = serializers.UUIDField(allow_null=True, required=False)
    sales_tax_code = serializers.UUIDField(allow_null=True, required=False)
    purchase_tax_code = serializers.UUIDField(allow_null=True, required=False)
    is_sold = serializers.BooleanField(required=False)
    is_purchased = serializers.BooleanField(required=False)
    custom_fields = serializers.DictField(required=False)
    image = serializers.UUIDField(allow_null=True, required=False)
    base_unit = serializers.UUIDField(allow_null=True, required=False)
    purchase_unit = serializers.UUIDField(allow_null=True, required=False)
    sales_unit = serializers.UUIDField(allow_null=True, required=False)
    quantity_precision = serializers.IntegerField(min_value=0, max_value=6, required=False)
    tracking_mode = serializers.ChoiceField(choices=TrackingMode.choices, required=False)
    #: Create the proposed inventory / COGS accounts for a tracked item (the preview's confirm).
    provision_accounts = serializers.BooleanField(required=False, default=False)


def _lookup(model: Any, ref: Any, field: str, message: str) -> Any:
    if ref is None:
        return None
    found = model.objects.filter(public_id=ref).first()
    if found is None:
        raise ValidationError({field: [message]})
    return found


def apply(item: Item, data: dict[str, Any]) -> None:
    """Copy validated input onto the item (shared with the import, H-01-T21)."""
    from numo9.files.models import Document
    from numo9.ledger.models import Account
    from numo9.tax.models import TaxCode

    for field in ITEM_FIELDS:
        if field in data:
            setattr(item, field, data[field])
    if "category" in data:
        item.category = _lookup(
            ItemCategory, data["category"], "category", _("This category doesn't exist.")
        )
    for field in ACCOUNT_FIELDS:
        if field in data:
            setattr(
                item, field, _lookup(Account, data[field], field, _("This account doesn't exist."))
            )
    for field in TAX_FIELDS:
        if field in data:
            setattr(
                item,
                field,
                _lookup(TaxCode, data[field], field, _("This tax code doesn't exist.")),
            )
    if "image" in data:
        item.image = _lookup(Document, data["image"], "image", _("This file doesn't exist."))
    from .models import Unit

    for field in UNIT_FIELDS:
        if field in data:
            setattr(item, field, _lookup(Unit, data[field], field, _("This unit doesn't exist.")))


class AccountsNeeded(Exception):
    """A tracked item would create accounts: the client shows them and confirms."""

    def __init__(self, accounts: list[dict[str, Any]]) -> None:
        super().__init__("inventory.item.accounts_needed")
        self.accounts = accounts

    def response(self) -> Response:
        return Response(
            {
                "code": "inventory.item.accounts_needed",
                "detail": _(
                    "A tracked item needs an Inventory account and a Cost of goods sold account. "
                    "Numo9 will create the accounts shown: confirm to continue."
                ),
                "accounts": self.accounts,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )


def _provision(item: Item, confirm: bool, user: Any) -> None:
    """A tracked item without accounts takes the organisation's (H-01-T08)."""
    if item.type != ItemType.TRACKED or (
        item.inventory_account_id is not None and item.cogs_account_id is not None
    ):
        return
    organisation = item.organisation
    proposals = provisioning.preview(organisation)
    if not confirm and any(p.action == "create" for p in proposals.values()):
        raise AccountsNeeded([p.as_dict() for p in proposals.values()])
    accounts = provisioning.apply(organisation, actor=user)
    if item.inventory_account_id is None:
        item.inventory_account = accounts[provisioning.INVENTORY]
    if item.cogs_account_id is None:
        item.cogs_account = accounts[provisioning.COGS]


def type_locked_response(error: DjangoValidationError) -> Response | None:
    """The 409 for the type lock (H-01-T09) and the base-unit lock (H-02-T09), else None."""
    for field, code in (
        ("type", ItemTypeLocked.code),
        ("base_unit", BaseUnitLocked.code),
        ("tracking_mode", TrackingLocked.code),
    ):
        for item in getattr(error, "error_dict", {}).get(field, []):
            if item.code == code:
                return Response(
                    {"code": code, "detail": str(item.messages[0]), "field": field},
                    status=status.HTTP_409_CONFLICT,
                )
    return None


def save(item: Item, data: dict[str, Any], user: Any) -> Item | Response:
    confirm = bool(data.pop("provision_accounts", False))
    with transaction.atomic():
        apply(item, data)
        if item.type == ItemType.TRACKED:
            require_feature(INVENTORY_WRITE)
        try:
            _provision(item, confirm, user)
        except AccountsNeeded as needed:
            return needed.response()
        try:
            item.save()
        except DjangoValidationError as error:
            locked = type_locked_response(error)
            if locked is not None:
                transaction.set_rollback(True)
                return locked
            raise drf_errors(error) from None
    return _one(item.public_id)


# ---- views ---------------------------------------------------------------------------------------


class ItemListView(APIView):
    queryset = Item._base_manager.none()  # tenant sweep: rows of Item

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_items_list",
        summary="Items, filtered by type, category subtree, status and search",
        parameters=[
            OpenApiParameter("type", str),
            OpenApiParameter("category", str),
            OpenApiParameter("status", str, enum=["active", "archived", "all"]),
            OpenApiParameter("q", str),
            OpenApiParameter("sold", bool),
            OpenApiParameter("purchased", bool),
            OpenApiParameter("ordering", str),
            OpenApiParameter("limit", int),
            OpenApiParameter("offset", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        items = filtered(params)
        if not inventory_included():
            items = items.exclude(type=ItemType.TRACKED)
        limit = _int(params, "limit", DEFAULT_LIMIT, 1, MAX_LIMIT)
        offset = _int(params, "offset", 0, 0, 10**9)
        count = items.count()
        page = list(items[offset : offset + limit])
        active = Item.objects.filter(deleted_at__isnull=True, status=ItemStatus.ACTIVE)
        return Response(
            {
                "results": [summary(i) for i in page],
                "count": count,
                "next_offset": offset + limit if offset + limit < count else None,
                "type_counts": {t: active.filter(type=t).count() for t in ItemType.values},
                "inventory_included": inventory_included(),
            }
        )

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_items_create",
        summary="Add an item (a tracked item takes or creates its inventory and COGS accounts)",
        request=ItemWriteSerializer,
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = ItemWriteSerializer(data=request.data)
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
        item.created_by_id = request.user.pk
        saved = save(item, data, request.user)
        if isinstance(saved, Response):
            return saved
        return Response(detail(saved), status=201)


class ItemAccountPreviewView(APIView):
    queryset = Item._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(INVENTORY_READ)
    @extend_schema(
        operation_id="inventory_items_account_preview",
        summary="The inventory and COGS accounts a tracked item would use or create",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        proposals = provisioning.preview(current_org())
        return Response(
            {
                "accounts": [p.as_dict() for p in proposals.values()],
                "needs_confirmation": any(p.action == "create" for p in proposals.values()),
            }
        )


class ItemDetailView(APIView):
    queryset = Item._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="inventory_items_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        item = _one(public_id)
        if item.type == ItemType.TRACKED:
            require_feature(INVENTORY_READ)
        return Response(detail(item))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_items_update",
        summary="Edit an item (409 when a tracked item with movements would change type)",
        request=ItemWriteSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        item = _one(public_id)
        if item.type == ItemType.TRACKED:
            require_feature(INVENTORY_WRITE)
        incoming = ItemWriteSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        saved = save(item, dict(incoming.validated_data), request.user)
        if isinstance(saved, Response):
            return saved
        return Response(detail(saved))


class _StatusView(APIView):
    queryset = Item._base_manager.none()
    archive = True

    def _change(self, public_id: Any) -> Response:
        item = _one(public_id)
        if item.type == ItemType.TRACKED:
            require_feature(INVENTORY_WRITE)
        try:
            item.archive() if self.archive else item.reactivate()
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(detail(_one(public_id)))


class ItemArchiveView(_StatusView):
    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_items_archive",
        summary="Archive an item: hidden from pickers, kept on every document",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self._change(public_id)


class ItemRestoreView(_StatusView):
    archive = False

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_items_restore",
        summary="Make an archived item active again",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self._change(public_id)


class ImageSerializer(serializers.Serializer[Any]):
    document = serializers.UUIDField()


class ItemImageView(APIView):
    """``PUT`` / ``DELETE inventory/items/<id>/image`` (H-01-T13): set or clear the picture."""

    queryset = Item._base_manager.none()

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_items_image_set",
        summary="Set the item's picture from an uploaded document (image, 5 MB at most)",
        request=ImageSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.files.models import Document

        item = _one(public_id)
        incoming = ImageSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        document = _lookup(
            Document, incoming.validated_data["document"], "document", _("This file doesn't exist.")
        )
        try:
            set_image(item, document)
        except ImageRefused as refused:
            raise ValidationError(
                {"document": [serializers.ErrorDetail(refused.message, code=refused.code)]}
            ) from None
        return Response(detail(_one(public_id)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="inventory_items_image_clear", responses={200: OpenApiTypes.OBJECT})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        clear_image(_one(public_id))
        return Response(detail(_one(public_id)))
