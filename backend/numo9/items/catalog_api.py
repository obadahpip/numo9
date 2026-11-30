"""Category, supplier-link, price-list and customer-price APIs (H-01-T11), under
``/api/v1/o/<org>/``.

- ``inventory/categories`` — ``GET`` the tree in display order (each with its full name, depth,
  parent and item count), ``POST`` a category; ``inventory/categories/<id>`` — ``GET``, ``PATCH``
  (name, sort, parent: a move takes the subtree), ``DELETE`` (refused while it has items or
  sub-categories: ``inventory.category.in_use``).
- ``inventory/items/<item>/suppliers`` — ``GET`` / ``POST`` an item's suppliers;
  ``…/suppliers/<id>`` — ``PATCH`` (``preferred: true`` makes it the preferred one, the previous
  one stops being it) and ``DELETE``.
- ``inventory/price-lists`` — ``GET`` / ``POST``; ``inventory/price-lists/<id>`` — ``GET``,
  ``PATCH`` (``is_default: true`` makes it the default), ``DELETE`` (refused while customers are
  assigned to it: ``inventory.pricelist.in_use``).
- ``inventory/price-lists/<list>/items`` — ``GET`` (``?item=``) / ``POST`` the list's prices;
  ``…/items/<id>`` — ``PATCH`` / ``DELETE``.
- ``inventory/price-lists/<list>/bulk-change`` — ``POST {"percent": "5", "apply": false,
  "items": [ids]?}``: every price of the list still in force (or of the items given) raised or
  lowered by the percentage, rounded to the cent — ``apply: false`` previews old and new prices,
  ``apply: true`` saves them in one audit batch (H-01-T19, ``numo9.items.price_changes``).
- ``contacts/<contact>/prices`` — ``GET`` the customer's price list and own prices, ``POST`` a
  customer price; ``…/prices/<id>`` — ``PATCH`` / ``DELETE``; ``contacts/<contact>/price-list`` —
  ``PUT {"price_list": id | null}`` assigns (or clears) the customer's list.

Rules are the models' (H-01-T02, T05, T06); refusals keep ``{field: [messages]}`` with the rule
codes. Features ``inventory.items.read`` / ``.write``; permissions ``inventory.items.view`` /
``.manage``. Every view names its model for the tenant sweep; nested routes use the parent's
public id attribute of the row (``item_public_id``, ``price_list_public_id``,
``contact_public_id``) so the sweep can build them.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .categories import full_name, ordered_tree
from .models import (
    ContactPriceList,
    CustomerItemPrice,
    Item,
    ItemCategory,
    ItemSupplier,
    PriceList,
    PriceListItem,
)
from .permissions import ITEMS_MANAGE, ITEMS_VIEW

READ = "inventory.items.read"
WRITE = "inventory.items.write"


def _saved(record: Any) -> Any:
    try:
        record.save()
    except DjangoValidationError as error:
        raise drf_errors(error) from None
    return record


def _get(model: Any, public_id: Any, **filters: Any) -> Any:
    found = model.objects.filter(public_id=public_id, deleted_at__isnull=True, **filters).first()
    if found is None:
        raise NotFound
    return found


def _ref(model: Any, ref: Any, field: str) -> Any:
    if ref is None:
        return None
    found = model.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ValidationError({field: [_("This record doesn't exist.")]})
    return found


def _num(value: Any) -> str | None:
    return None if value is None else f"{value:f}"


def _valid(
    serializer: type[serializers.Serializer[Any]], data: Any, partial: bool
) -> dict[str, Any]:
    incoming = serializer(data=data, partial=partial)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


# ---- categories ----------------------------------------------------------------------------------


def category_body(category: ItemCategory, name: str | None = None, items: int | None = None) -> Any:
    return {
        "id": str(category.public_id),
        "name": category.name,
        "full_name": name if name is not None else full_name(category),
        "depth": category.depth,
        "sort": category.sort,
        "parent": str(category.parent.public_id) if category.parent is not None else None,
        "item_count": items,
    }


class CategorySerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=80, required=False)
    sort = serializers.IntegerField(min_value=0, required=False)
    # DRF moves declared fields off the class; ``Field.parent`` is only shadowed for mypy.
    parent = serializers.UUIDField(allow_null=True, required=False)  # type: ignore[assignment]


def _apply_category(category: ItemCategory, data: dict[str, Any]) -> ItemCategory:
    for field in ("name", "sort"):
        if field in data:
            setattr(category, field, data[field])
    if "parent" in data:
        category.parent = _ref(ItemCategory, data["parent"], "parent")
    return _saved(category)  # type: ignore[no-any-return]


class CategoryListView(APIView):
    queryset = ItemCategory._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="inventory_categories_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        counts = dict(
            Item.objects.filter(deleted_at__isnull=True, category__isnull=False)
            .values("category")
            .annotate(n=Count("pk"))
            .values_list("category", "n")
        )
        nodes = ordered_tree(current_org())
        parents = {n.category.pk: n.category for n in nodes}
        body = []
        for node in nodes:
            category = node.category
            if category.parent_id is not None:
                category.parent = parents.get(category.parent_id)
            body.append(category_body(category, node.full_name, counts.get(category.pk, 0)))
        return Response({"results": body})

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_categories_create",
        request=CategorySerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(CategorySerializer, request.data, partial=False)
        category = _apply_category(ItemCategory(organisation=current_org()), data)
        return Response(category_body(category), status=201)


class CategoryDetailView(APIView):
    queryset = ItemCategory._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="inventory_categories_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(category_body(_get(ItemCategory, public_id)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_categories_update",
        request=CategorySerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        data = _valid(CategorySerializer, request.data, partial=True)
        return Response(category_body(_apply_category(_get(ItemCategory, public_id), data)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="inventory_categories_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        category = _get(ItemCategory, public_id)
        in_use = (
            Item.objects.filter(category=category, deleted_at__isnull=True).count()
            + ItemCategory.objects.filter(parent=category, deleted_at__isnull=True).count()
        )
        if in_use:
            raise ValidationError(
                {
                    "category": [
                        serializers.ErrorDetail(
                            _(
                                "%(name)s still has items or sub-categories. Move them to "
                                "another category first."
                            )
                            % {"name": category.name},
                            code="inventory.category.in_use",
                        )
                    ]
                }
            )
        category.soft_delete()
        return Response(status=204)


# ---- item suppliers -----------------------------------------------------------------------------


def supplier_body(link: ItemSupplier) -> dict[str, Any]:
    return {
        "id": str(link.public_id),
        "item": str(link.item.public_id),
        "supplier": {"id": str(link.supplier.public_id), "name": link.supplier.display_name},
        "supplier_sku": link.supplier_sku,
        "last_cost": _num(link.last_cost),
        "currency": link.currency,
        "lead_time_days": link.lead_time_days,
        "min_order_qty": _num(link.min_order_qty),
        "preferred": link.preferred,
    }


class SupplierSerializer(serializers.Serializer[Any]):
    supplier = serializers.UUIDField(required=False)
    supplier_sku = serializers.CharField(max_length=64, allow_blank=True, required=False)
    last_cost = serializers.DecimalField(
        max_digits=18, decimal_places=4, allow_null=True, required=False
    )
    currency = serializers.CharField(max_length=3, allow_blank=True, required=False)
    lead_time_days = serializers.IntegerField(min_value=0, allow_null=True, required=False)
    min_order_qty = serializers.DecimalField(
        max_digits=18, decimal_places=4, allow_null=True, required=False
    )
    preferred = serializers.BooleanField(required=False)


def _apply_supplier(link: ItemSupplier, data: dict[str, Any]) -> ItemSupplier:
    from numo9.contacts.models import Contact

    make_preferred = data.pop("preferred", None)
    if "supplier" in data:
        link.supplier = _ref(Contact, data.pop("supplier"), "supplier")
    for field, value in data.items():
        setattr(link, field, value)
    with transaction.atomic():
        if make_preferred is False:
            link.preferred = False
        _saved(link)
        if make_preferred:
            link.make_preferred()
    return link


class ItemSupplierListView(APIView):
    queryset = ItemSupplier._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_item_suppliers_list", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any, item_public_id: Any) -> Response:
        item = _get(Item, item_public_id)
        links = ItemSupplier.objects.filter(item=item, deleted_at__isnull=True).select_related(
            "supplier", "item"
        )
        return Response({"results": [supplier_body(link) for link in links]})

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_item_suppliers_create",
        request=SupplierSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, item_public_id: Any) -> Response:
        item = _get(Item, item_public_id)
        data = _valid(SupplierSerializer, request.data, partial=False)
        if not data.get("supplier"):
            raise ValidationError({"supplier": [_("Choose the supplier.")]})
        link = _apply_supplier(ItemSupplier(organisation=current_org(), item=item), data)
        return Response(supplier_body(link), status=201)


class ItemSupplierDetailView(APIView):
    queryset = ItemSupplier._base_manager.none()

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_item_suppliers_update",
        request=SupplierSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, item_public_id: Any, public_id: Any) -> Response:
        link = _get(ItemSupplier, public_id, item__public_id=item_public_id)
        data = _valid(SupplierSerializer, request.data, partial=True)
        return Response(supplier_body(_apply_supplier(link, data)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="inventory_item_suppliers_delete", responses={204: None})
    def delete(self, request: Request, org: Any, item_public_id: Any, public_id: Any) -> Response:
        _get(ItemSupplier, public_id, item__public_id=item_public_id).soft_delete()
        return Response(status=204)


# ---- price lists ------------------------------------------------------------------------------


def price_list_body(price_list: PriceList) -> dict[str, Any]:
    return {
        "id": str(price_list.public_id),
        "name": price_list.name,
        "currency": price_list.currency,
        "tax_inclusive": price_list.tax_inclusive,
        "is_default": price_list.is_default,
        "item_count": getattr(price_list, "item_count", None),
        "customer_count": getattr(price_list, "customer_count", None),
    }


class PriceListSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=80, required=False)
    currency = serializers.CharField(max_length=3, required=False)
    tax_inclusive = serializers.BooleanField(required=False)
    is_default = serializers.BooleanField(required=False)


def _apply_price_list(price_list: PriceList, data: dict[str, Any]) -> PriceList:
    make_default = data.pop("is_default", None)
    for field, value in data.items():
        setattr(price_list, field, value)
    with transaction.atomic():
        if make_default is False:
            price_list.is_default = False
        _saved(price_list)
        if make_default:
            price_list.make_default()
    return price_list


def _counted() -> Any:
    return (
        PriceList.objects.filter(deleted_at__isnull=True)
        .annotate(
            item_count=Count(
                "entries__item", filter=Q(entries__deleted_at__isnull=True), distinct=True
            ),
            customer_count=Count(
                "contact_assignments",
                filter=Q(contact_assignments__deleted_at__isnull=True),
                distinct=True,
            ),
        )
        .order_by("-is_default", "name")
    )  # Meta.ordering is dropped by the GROUP BY


class PriceListListView(APIView):
    queryset = PriceList._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="inventory_price_lists_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        return Response({"results": [price_list_body(p) for p in _counted()]})

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_price_lists_create",
        request=PriceListSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(PriceListSerializer, request.data, partial=False)
        price_list = _apply_price_list(PriceList(organisation=current_org()), data)
        return Response(price_list_body(price_list), status=201)


class PriceListDetailView(APIView):
    queryset = PriceList._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="inventory_price_lists_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        found = _counted().filter(public_id=public_id).first()
        if found is None:
            raise NotFound
        return Response(price_list_body(found))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_price_lists_update",
        request=PriceListSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        data = _valid(PriceListSerializer, request.data, partial=True)
        return Response(price_list_body(_apply_price_list(_get(PriceList, public_id), data)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="inventory_price_lists_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        price_list = _get(PriceList, public_id)
        if ContactPriceList.objects.filter(price_list=price_list, deleted_at__isnull=True).exists():
            raise ValidationError(
                {
                    "price_list": [
                        serializers.ErrorDetail(
                            _(
                                "Customers buy from %(name)s. Assign them another list first, "
                                "then delete it."
                            )
                            % {"name": price_list.name},
                            code="inventory.pricelist.in_use",
                        )
                    ]
                }
            )
        with transaction.atomic():
            for entry in PriceListItem.objects.filter(
                price_list=price_list, deleted_at__isnull=True
            ):
                entry.soft_delete()
            if price_list.is_default:
                price_list.is_default = False
                price_list.save(update_fields=["is_default", "updated_at"])
            price_list.soft_delete()
        return Response(status=204)


# ---- prices (list entries and customer prices) ------------------------------------------------


def price_body(price: Any) -> dict[str, Any]:
    body = {
        "id": str(price.public_id),
        "item": {"id": str(price.item.public_id), "code": price.item.code, "name": price.item.name},
        "price": _num(price.price),
        "min_qty": _num(price.min_qty.normalize()),
        "valid_from": price.valid_from,
        "valid_to": price.valid_to,
    }
    if isinstance(price, CustomerItemPrice):
        body["currency"] = price.currency
    return body


class PriceSerializer(serializers.Serializer[Any]):
    item = serializers.UUIDField(required=False)
    price = serializers.DecimalField(max_digits=18, decimal_places=4, required=False)
    min_qty = serializers.DecimalField(max_digits=18, decimal_places=4, required=False)
    valid_from = serializers.DateField(allow_null=True, required=False)
    valid_to = serializers.DateField(allow_null=True, required=False)
    currency = serializers.CharField(max_length=3, allow_blank=True, required=False)


def _apply_price(price: Any, data: dict[str, Any]) -> Any:
    if "item" in data:
        price.item = _ref(Item, data.pop("item"), "item")
    if not isinstance(price, CustomerItemPrice):
        data.pop("currency", None)
    for field, value in data.items():
        setattr(price, field, value)
    return _saved(price)


def _require_new_price(data: dict[str, Any]) -> None:
    missing = {
        f: [_("Choose the item.") if f == "item" else _("Enter the price.")]
        for f in ("item", "price")
        if data.get(f) is None
    }
    if missing:
        raise ValidationError(missing)


class PriceListItemsView(APIView):
    queryset = PriceListItem._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_price_list_items_list", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any, price_list_public_id: Any) -> Response:
        price_list = _get(PriceList, price_list_public_id)
        entries = PriceListItem.objects.filter(
            price_list=price_list, deleted_at__isnull=True
        ).select_related("item")
        item = request.query_params.get("item")
        if item:
            entries = entries.filter(item__public_id=item)
        entries = entries.order_by("item__code", "min_qty", "valid_from")
        return Response({"results": [price_body(e) for e in entries]})

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_price_list_items_create",
        request=PriceSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, price_list_public_id: Any) -> Response:
        price_list = _get(PriceList, price_list_public_id)
        data = _valid(PriceSerializer, request.data, partial=False)
        _require_new_price(data)
        entry = _apply_price(PriceListItem(organisation=current_org(), price_list=price_list), data)
        return Response(price_body(entry), status=201)


class PriceListItemDetailView(APIView):
    queryset = PriceListItem._base_manager.none()

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_price_list_items_update",
        request=PriceSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(
        self, request: Request, org: Any, price_list_public_id: Any, public_id: Any
    ) -> Response:
        entry = _get(PriceListItem, public_id, price_list__public_id=price_list_public_id)
        data = _valid(PriceSerializer, request.data, partial=True)
        return Response(price_body(_apply_price(entry, data)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="inventory_price_list_items_delete", responses={204: None})
    def delete(
        self, request: Request, org: Any, price_list_public_id: Any, public_id: Any
    ) -> Response:
        _get(PriceListItem, public_id, price_list__public_id=price_list_public_id).soft_delete()
        return Response(status=204)


def _customer(public_id: Any) -> Any:
    from numo9.contacts.models import Contact

    return _get(Contact, public_id)


def _assigned(contact: Any) -> Any:
    return (
        ContactPriceList.objects.filter(contact=contact, deleted_at__isnull=True)
        .select_related("price_list")
        .first()
    )


class ContactPricesView(APIView):
    queryset = CustomerItemPrice._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="contact_prices_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, contact_public_id: Any) -> Response:
        contact = _customer(contact_public_id)
        assignment = _assigned(contact)
        prices = (
            CustomerItemPrice.objects.filter(contact=contact, deleted_at__isnull=True)
            .select_related("item")
            .order_by("item__code", "min_qty", "valid_from")
        )
        return Response(
            {
                "price_list": price_list_body(assignment.price_list) if assignment else None,
                "results": [price_body(p) for p in prices],
            }
        )

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contact_prices_create",
        request=PriceSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, contact_public_id: Any) -> Response:
        contact = _customer(contact_public_id)
        data = _valid(PriceSerializer, request.data, partial=False)
        _require_new_price(data)
        price = _apply_price(CustomerItemPrice(organisation=current_org(), contact=contact), data)
        return Response(price_body(price), status=201)


class ContactPriceDetailView(APIView):
    queryset = CustomerItemPrice._base_manager.none()

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contact_prices_update",
        request=PriceSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, contact_public_id: Any, public_id: Any) -> Response:
        price = _get(CustomerItemPrice, public_id, contact__public_id=contact_public_id)
        data = _valid(PriceSerializer, request.data, partial=True)
        return Response(price_body(_apply_price(price, data)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="contact_prices_delete", responses={204: None})
    def delete(
        self, request: Request, org: Any, contact_public_id: Any, public_id: Any
    ) -> Response:
        _get(CustomerItemPrice, public_id, contact__public_id=contact_public_id).soft_delete()
        return Response(status=204)


class AssignSerializer(serializers.Serializer[Any]):
    price_list = serializers.UUIDField(allow_null=True)


class ContactPriceListView(APIView):
    queryset = ContactPriceList._base_manager.none()

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contact_price_list_assign",
        summary="Assign the customer's price list (null clears it)",
        request=AssignSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, contact_public_id: Any) -> Response:
        contact = _customer(contact_public_id)
        data = _valid(AssignSerializer, request.data, partial=False)
        price_list = _ref(PriceList, data["price_list"], "price_list")
        with transaction.atomic():
            current = _assigned(contact)
            if current is not None and (
                price_list is None or current.price_list_id != price_list.pk
            ):
                current.soft_delete()
                current = None
            if price_list is not None and current is None:
                current = _saved(
                    ContactPriceList(
                        organisation=current_org(), contact=contact, price_list=price_list
                    )
                )
        return Response({"price_list": price_list_body(price_list) if price_list else None})


class BulkChangeSerializer(serializers.Serializer[Any]):
    percent = serializers.DecimalField(max_digits=7, decimal_places=3)
    apply = serializers.BooleanField(default=False)
    items = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=10000)


class PriceListBulkChangeView(APIView):
    queryset = PriceListItem._base_manager.none()

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_price_list_bulk_change",
        summary="Raise or lower a price list's prices by a percentage: preview, then apply",
        request=BulkChangeSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, price_list_public_id: Any) -> Response:
        from .price_changes import MAX_PERCENT, change_prices

        price_list = _get(PriceList, price_list_public_id)
        data = _valid(BulkChangeSerializer, request.data, partial=False)
        percent = data["percent"]
        if abs(percent) > MAX_PERCENT or percent == 0:
            raise ValidationError(
                {"percent": [_("Enter a change between -100 % and +100 %, other than 0.")]}
            )
        items = [str(i) for i in data.get("items") or []] or None
        changes = change_prices(price_list, percent, items=items, apply=data["apply"])
        return Response(
            {
                "applied": data["apply"],
                "percent": f"{percent.normalize():f}",
                "count": len(changes),
                "results": [c.as_dict() for c in changes],
            }
        )
