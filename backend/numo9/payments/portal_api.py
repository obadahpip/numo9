"""The portal's services shop (P-03-T08): ``/api/v1/o/<org>/portal/services/…``.

The plan's ``/api/v1/portal/services/`` — under the organisation prefix like every organisation
route, so the active organisation comes from the URL and the tenant sweep covers it (A-01-T06).
Feature: the free Practice set (``practice.services.read`` / ``practice.engagements.write``):
every organisation may buy from its accountant; permission ``purchases.practice_services.view``
to see, ``….buy`` to buy.

- ``GET portal/services`` — per practice actively serving the organisation: its name, whether it
  can take payments now (``onboarded`` — else the shop says "Contact your accountant to buy",
  P-03-T11), and its **portal-visible, live, priced** services (archived, internal — not
  portal-visible — deleted or unpriced services are never listed) with today's quote for this
  organisation (price, tax lines for its province, total); ``can_buy``; the organisation's bill
  setting and whether its package has Accounting (``bills``: recorded / disabled /
  no_accounting — the notice when bills are skipped).
- ``GET portal/services/<service>`` — one listed service with its deliverables ("What's
  included") and whether the practice asks for a signed engagement letter.
- ``POST portal/services/<service>/buy`` ``{"expected_total"}`` — ``checkout.start_checkout``:
  ``{"purchase", "checkout_url"}``; refusals: 404 ``payments.shop.unavailable``, 409
  ``payments.shop.not_onboarded`` / ``no_billing_org`` / ``price_changed`` (with ``quote``), 403
  without the buy permission.
- ``GET portal/services/purchases`` and ``…/purchases/<purchase>`` — the organisation's
  purchases (status, totals, engagement, bill outcome): the success / failure page reads one.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org, practice_context

from .checkout import quote, serves, shop_gateway, start_checkout
from .models import BillOutcome, PurchaseStatus, ServicePurchase
from .permissions import SHOP_BUY, SHOP_VIEW

READ = "practice.services.read"
BUY = "practice.engagements.write"


def _organisation() -> Any:
    organisation = current_org()
    if organisation is None:
        raise NotFound
    return organisation


def serving_practices(organisation: Any) -> list[Any]:
    from numo9.tenancy.models import Practice

    return list(
        Practice.objects.filter(
            assignments__organisation=organisation, assignments__active=True
        ).order_by("name")
    )


def listed_services(practice: Any) -> list[Any]:
    from numo9.practice.catalogue import is_purchasable
    from numo9.practice.models import Service

    with practice_context(practice):
        rows = Service.objects.filter(
            portal_visible=True, archived_at__isnull=True, deleted_at__isnull=True
        ).order_by("name")
        return [service for service in rows if is_purchasable(service)]


def _service(organisation: Any, public_id: Any) -> Any:
    from numo9.practice.models import Service

    found = Service._base_manager.filter(public_id=public_id).select_related("practice").first()
    if found is None or not serves(found.practice, organisation):
        raise NotFound
    if found not in listed_services(found.practice):
        raise NotFound
    return found


def service_row(service: Any, organisation: Any) -> dict[str, Any]:
    offer = quote(service, organisation)
    return {
        "id": str(service.public_id),
        "name": service.name,
        "code": service.code,
        "description": service.description,
        "billing_type": service.billing_type,
        "unit_label": service.unit_label,
        "quote": offer.as_dict(),
    }


def bills_notice(organisation: Any) -> str:
    from .service_bills import wants_bill

    return str(wants_bill(organisation) or BillOutcome.RECORDED)


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


def purchase_row(purchase: ServicePurchase) -> dict[str, Any]:
    engagement = purchase.engagement
    return {
        "id": str(purchase.public_id),
        "created_at": _iso(purchase.created_at),
        "service": {"id": str(purchase.service.public_id), "name": purchase.description},
        "practice": {"id": str(purchase.practice.public_id), "name": purchase.practice.name},
        "status": purchase.status,
        "status_label": str(PurchaseStatus(purchase.status).label),
        "subtotal": f"{purchase.subtotal:.2f}",
        "tax_lines": purchase.tax_lines,
        "tax_total": f"{purchase.tax_total:.2f}",
        "total": f"{purchase.total:.2f}",
        "currency": purchase.currency,
        "failure_message": purchase.failure_message,
        "fulfilled_at": _iso(purchase.fulfilled_at),
        "expires_at": _iso(purchase.expires_at),
        "checkout_url": purchase.checkout_url if purchase.status == PurchaseStatus.OPEN else "",
        "invoice_number": purchase.invoice_number,
        "bill": {
            "outcome": purchase.bill_outcome,
            "number": purchase.bill_number,
            "id": str(purchase.bill.public_id) if purchase.bill is not None else None,
        },
        "engagement": (
            None
            if engagement is None
            else {
                "id": str(engagement.public_id),
                "number": engagement.number,
                "status": engagement.status,
            }
        ),
    }


def org_purchases(organisation: Any) -> Any:
    return (
        ServicePurchase._base_manager.filter(organisation=organisation, deleted_at__isnull=True)
        .select_related("practice", "service", "engagement", "bill")
        .order_by("-created_at", "-id")
    )


class ShopView(APIView):
    @requires_permission(SHOP_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="portal_services_list",
        summary="Services the organisation's accountants sell in the portal, with today's quote",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        organisation = _organisation()
        practices = []
        for practice in serving_practices(organisation):
            services = listed_services(practice)
            if not services:
                continue
            practices.append(
                {
                    "id": str(practice.public_id),
                    "name": practice.name,
                    "onboarded": shop_gateway(practice) is not None,
                    "services": [service_row(s, organisation) for s in services],
                }
            )
        return Response(
            {
                "organisation": str(organisation.public_id),
                "can_buy": has_perm(request.user, organisation, SHOP_BUY.key),
                "bills": bills_notice(organisation),
                "practices": practices,
            }
        )


class ShopServiceView(APIView):
    @requires_permission(SHOP_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="portal_services_detail",
        summary="One service: what's included, today's quote, letter required",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .service_engagements import requires_letter

        organisation = _organisation()
        service = _service(organisation, public_id)
        practice = service.practice
        return Response(
            {
                **service_row(service, organisation),
                "deliverables": [
                    {"key": d.get("key"), "label": d.get("label"), "kind": d.get("kind")}
                    for d in (service.deliverables or [])
                ],
                "practice": {
                    "id": str(practice.public_id),
                    "name": practice.name,
                    "onboarded": shop_gateway(practice) is not None,
                },
                "letter_required": requires_letter(practice),
                "can_buy": has_perm(request.user, organisation, SHOP_BUY.key),
                "bills": bills_notice(organisation),
            }
        )


class BuySerializer(serializers.Serializer[Any]):
    expected_total = serializers.CharField(required=False, allow_blank=True)


class ShopBuyView(APIView):
    @requires_permission(SHOP_BUY.key)
    @requires_feature(BUY)
    @extend_schema(
        operation_id="portal_services_buy",
        summary="Buy a service: snapshot the price and open the Stripe Checkout session",
        request=BuySerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        organisation = _organisation()
        service = _service(organisation, public_id)
        data = BuySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        raw = (data.validated_data.get("expected_total") or "").strip()
        try:
            expected = Decimal(raw) if raw else None
        except InvalidOperation:
            raise serializers.ValidationError({"expected_total": ["Enter an amount."]}) from None
        purchase = start_checkout(service, organisation, request.user, expected_total=expected)
        return Response({"purchase": purchase_row(purchase), "checkout_url": purchase.checkout_url})


class PurchasesView(APIView):
    @requires_permission(SHOP_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="portal_service_purchases",
        summary="The organisation's purchases of practice services",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = [purchase_row(p) for p in org_purchases(_organisation())[:200]]
        return Response({"count": len(rows), "purchases": rows})


class PurchaseView(APIView):
    @requires_permission(SHOP_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="portal_service_purchase",
        summary="One purchase: status, totals, engagement and bill (success / failure page)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        found = org_purchases(_organisation()).filter(public_id=public_id).first()
        if found is None:
            raise NotFound
        return Response(purchase_row(found))
