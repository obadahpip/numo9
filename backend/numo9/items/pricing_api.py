"""Price resolution endpoint (H-01-T12): ``GET /api/v1/o/<org>/inventory/prices/resolve``.

Called by the document grid when an item is picked (and when the quantity, customer or date
changes): ``?item=<id>&contact=<id>&date=YYYY-MM-DD&qty=<n>&currency=CAD&side=sales``. Answers the
resolved price with its source label (``numo9.items.pricing``) and the item's line defaults —
description, account, tax code — so one request fills the line. ``side=purchase`` answers the
item's base cost and purchase defaults (price lists are for sales). A handful of indexed queries:
p95 under 50 ms (tests/test_items_price_resolve_api.py measures it).

Feature ``accounting.items_basic.read`` (services resolve on every package); permission
``inventory.items.view``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission

from .api import READ, _account, _money, _tax_code
from .models import Item
from .permissions import ITEMS_VIEW
from .pricing import resolve_price


def _required(params: Any, name: str) -> str:
    value = (params.get(name) or "").strip()
    if not value:
        raise ValidationError({name: [_("This field is required.")]})
    return value


def _found(model: Any, ref: str, field: str, *related: str) -> Any:
    import uuid

    try:
        key = uuid.UUID(ref)
    except ValueError:
        key = None
    found = (
        model.objects.filter(public_id=key, deleted_at__isnull=True)
        .select_related(*related)
        .first()
        if key
        else None
    )
    if found is None:
        raise ValidationError({field: [_("This record doesn't exist.")]})
    return found


def line_defaults(item: Item, side: str) -> dict[str, Any]:
    sales = side == "sales"
    return {
        "item": {
            "id": str(item.public_id),
            "code": item.code,
            "name": item.name,
            "type": item.type,
            "is_tracked": item.is_tracked,
            "is_service": item.is_service,
        },
        "description": item.description or item.name,
        "account": _account(item.sales_account if sales else item.purchase_account),
        "tax_code": _tax_code(item.sales_tax_code if sales else item.purchase_tax_code),
        "tax_key": item.sales_tax_key if sales else item.purchase_tax_key,
    }


class PriceResolveView(APIView):
    queryset = Item._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_prices_resolve",
        summary="The price of an item on a line, with its source, and the line defaults",
        parameters=[
            OpenApiParameter("item", str, required=True),
            OpenApiParameter("contact", str),
            OpenApiParameter("date", str),
            OpenApiParameter("qty", str),
            OpenApiParameter("currency", str),
            OpenApiParameter("side", str, enum=["sales", "purchase"]),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.contacts.models import Contact

        params = request.query_params
        side = params.get("side") or "sales"
        if side not in ("sales", "purchase"):
            raise ValidationError({"side": [_("Use sales or purchase.")]})
        related = (
            ("sales_account", "sales_tax_code")
            if side == "sales"
            else ("purchase_account", "purchase_tax_code")
        )
        item = _found(Item, _required(params, "item"), "item", *related)
        contact = _found(Contact, params["contact"], "contact") if params.get("contact") else None
        try:
            day = dt.date.fromisoformat(params["date"]) if params.get("date") else None
        except ValueError:
            raise ValidationError({"date": [_("Use a date like 2026-11-07.")]}) from None
        try:
            qty = Decimal(params.get("qty") or "1")
        except InvalidOperation:
            raise ValidationError({"qty": [_("Enter a number.")]}) from None
        body = line_defaults(item, side)
        if side == "sales":
            resolved = resolve_price(
                item, contact=contact, on=day, qty=qty, currency=params.get("currency")
            ).as_dict()
            resolved["price"] = _money(Decimal(resolved["price"])) if resolved["price"] else None
        else:
            resolved = {
                "price": _money(item.purchase_price),
                "currency": "CAD",
                "source": "base" if item.purchase_price is not None else "none",
                "label": _("Base cost") if item.purchase_price is not None else "",
                "tax_inclusive": False,
            }
        return Response({**body, "price": resolved})
