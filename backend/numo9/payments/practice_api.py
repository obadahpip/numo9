"""A practice's own Stripe account (P-01-T17), for selling its services to client organisations
(P-03 pay-per-service): the same gateway service, owner = the practice. Under ``/api/v1/practice/
payments/…`` with the practice from ``?practice=`` / the body / the practice header (the user's
only practice when omitted; another practice → 404, like the workspace API). Practices are free on
Numo9, so there is no feature gate; the permission ``practice.payments.manage`` (practice scope —
practice admins) is checked in the view.

- ``GET practice/payments/gateway`` — connected, steps, status, banner, the card (no accounting
  mapping: a practice's books aren't in Numo9 here — P-03 decides where its sales are recorded);
- ``POST practice/payments/gateway/connect`` — the practice's Express account (once) and an
  Account Session secret; ``POST …/onboarding-link`` (hosted fallback returning to
  ``/p/<practice>/settings/payments``); ``POST …/refresh``.
- ``GET practice/service-sales`` (P-03-T10) — what clients bought in the portal (``?status=``,
  ``?organisation=``): date, client, service, total, status, the practice's invoice (linked when the
  person may open the billing organisation), the engagement and the client's bill (number and link
  only for people who may open that client) — ``practice.services.view``.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.audit.service import record
from numo9.catalogue.drf import CORE, requires_feature
from numo9.i18n import errors
from numo9.i18n.errors import CatalogueError, api_error
from numo9.rbac.drf import AUTHENTICATED, checks_practice_permission, requires_permission
from numo9.rbac.resolver import has_practice_perm
from numo9.tenancy.models import Practice

from . import onboarding
from .api import steps_of
from .errors import NOT_CONNECTED
from .health import card_for
from .models import GatewayStatus, PaymentGatewayAccount
from .permissions import PRACTICE_PAYMENTS_MANAGE
from .presentation import banner_for


def _practice(request: Request) -> Practice:
    from numo9.workspace.api import resolve_practice

    given = request.data.get("practice") if isinstance(request.data, dict) else None
    practice = resolve_practice(request, str(given) if given else None)
    if not has_practice_perm(request.user, practice, PRACTICE_PAYMENTS_MANAGE.key):
        raise api_error(errors.PERMISSION_DENIED, action=str(PRACTICE_PAYMENTS_MANAGE.label))
    return practice


def payload(practice: Practice, gateway: PaymentGatewayAccount | None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "practice": {"id": str(practice.public_id), "name": practice.name},
        "connected": gateway is not None and bool(gateway.stripe_account_id),
        "steps": steps_of(gateway),
        "card": card_for(gateway),
        "publishable_key": getattr(settings, "STRIPE_PUBLISHABLE_KEY", ""),
        "gateway": None,
    }
    if gateway is not None:
        body["gateway"] = {
            "status": gateway.status,
            "status_label": str(GatewayStatus(gateway.status).label),
            "mode": gateway.mode,
            "account": gateway.masked_account,
            "charges_enabled": gateway.charges_enabled,
            "payouts_enabled": gateway.payouts_enabled,
            "banner": banner_for(gateway),
        }
    return body


def _required(practice: Practice) -> PaymentGatewayAccount:
    gateway = onboarding.active_gateway(practice=practice)
    if gateway is None:
        raise CatalogueError(NOT_CONNECTED)
    return gateway


class PracticeGatewayView(APIView):
    required_feature = CORE  # the Practice product is free: never gated

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="practice_payments_gateway",
        summary="The practice's own Stripe account: connection, status, steps, banner",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        practice = _practice(request)
        return Response(payload(practice, onboarding.active_gateway(practice=practice)))


class PracticeConnectView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="practice_payments_connect",
        summary="Create (once) the practice's Stripe Express account and start onboarding",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request) -> Response:
        practice = _practice(request)
        existed = onboarding.active_gateway(practice=practice)
        gateway = onboarding.connect(practice, request.user)
        if existed is None or not existed.stripe_account_id:
            record(
                "payments.gateway.connected",
                obj=gateway,
                organisation=None,
                practice=practice,
                object_type="payments.PaymentGatewayAccount",
                object_id=str(gateway.public_id),
                object_label=gateway.masked_account,
                changes={"account": ["", gateway.masked_account]},
                actor=request.user,
            )
        secret = (
            onboarding.onboarding_session(gateway) if gateway.status != GatewayStatus.ACTIVE else ""
        )
        return Response({"client_secret": secret, **payload(practice, gateway)})


class PracticeOnboardingLinkView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="practice_payments_onboarding_link",
        summary="A hosted Stripe onboarding link for the practice's account",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request) -> Response:
        from numo9.notifications.channels import absolute_link

        practice = _practice(request)
        back = absolute_link(f"/p/{practice.public_id}/settings/payments")
        url = onboarding.onboarding_link(
            _required(practice),
            refresh_url=f"{back}?onboarding=refresh",
            return_url=f"{back}?onboarding=done",
        )
        return Response({"url": url})


class PracticeRefreshView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="practice_payments_refresh",
        summary="Ask Stripe for the practice account's status now",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request) -> Response:
        practice = _practice(request)
        return Response(payload(practice, onboarding.refresh(_required(practice))))


# ---- service sales (P-03-T10): what clients bought in the portal ---------------------------------


def _sales_practice(request: Request) -> Practice:
    from numo9.workspace.api import resolve_practice

    practice = resolve_practice(request)
    if not has_practice_perm(request.user, practice, "practice.services.view"):
        raise api_error(errors.PERMISSION_DENIED, action="practice.services.view")
    return practice


def sale_row(purchase: Any, practice: Practice, visible: set[int]) -> dict[str, Any]:
    """One purchase as the practice sees it; the client's bill only when the person may open the
    client organisation (A-01 access), the practice's invoice in its billing organisation."""
    from .models import PurchaseStatus

    engagement = purchase.engagement
    books = purchase.billing_organisation
    invoice = purchase.invoice
    bill = purchase.bill if purchase.organisation_id in visible else None
    return {
        "id": str(purchase.public_id),
        "created_at": purchase.created_at.isoformat(),
        "organisation": {
            "id": str(purchase.organisation.public_id),
            "name": purchase.organisation.name,
        },
        "service": {"id": str(purchase.service.public_id), "name": purchase.description},
        "total": f"{purchase.total:.2f}",
        "currency": purchase.currency,
        "status": purchase.status,
        "status_label": str(PurchaseStatus(purchase.status).label),
        "failure_message": purchase.failure_message,
        "invoice": (
            None
            if invoice is None or books is None
            else {
                "number": purchase.invoice_number,
                "href": f"/o/{books.public_id}/sales/invoices/{invoice.public_id}"
                if books.pk in visible
                else None,
            }
        ),
        "engagement": (
            None
            if engagement is None
            else {
                "number": engagement.number,
                "href": f"/p/{practice.public_id}/engagements/{engagement.public_id}",
            }
        ),
        "bill": {
            "outcome": purchase.bill_outcome,
            "number": purchase.bill_number if bill is not None else "",
            "href": f"/o/{purchase.organisation.public_id}/purchases/bills/{bill.public_id}"
            if bill is not None
            else None,
        },
    }


class PracticeServiceSalesView(APIView):
    @requires_permission(AUTHENTICATED)
    @checks_practice_permission("practice.services.view")
    @requires_feature("practice.services.read")
    @extend_schema(
        operation_id="practice_service_sales",
        summary="Services clients bought in the portal: status and links (filters status, client)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        from numo9.tenancy.access import accessible_organisations
        from numo9.tenancy.context import practice_context

        from .models import ServicePurchase

        practice = _sales_practice(request)
        visible = set(accessible_organisations(request.user).values_list("pk", flat=True))
        with practice_context(practice):
            rows = ServicePurchase.objects.filter(deleted_at__isnull=True).select_related(
                "organisation", "service", "engagement", "bill", "invoice", "billing_organisation"
            )
            status = request.query_params.get("status") or ""
            if status:
                rows = rows.filter(status=status)
            client = request.query_params.get("organisation") or ""
            if client:
                rows = rows.filter(organisation__public_id=client)
            sales = [
                sale_row(p, practice, visible) for p in rows.order_by("-created_at", "-id")[:500]
            ]
        return Response(
            {
                "practice": {"id": str(practice.public_id), "name": practice.name},
                "count": len(sales),
                "sales": sales,
            }
        )
