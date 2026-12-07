"""The contact's "Payment method on file" (P-04-T10), under
``/api/v1/o/<org>/contacts/<contact>/payment-methods`` — feature ``accounting.online_payments``.

- ``GET payment-methods`` — whether automatic payments can be set up (online payments active,
  methods offered), the contact's mandates (method, status, bank or brand, last 4, authorized /
  ended, setup-link expiry — never Stripe secrets or bank numbers), the contact's "collect
  automatically" setting and its recent automatic collections (invoice, amount, status, attempts,
  next try, last failure). ``contacts.contacts.view``.
- ``POST payment-methods/setup-link`` ``{"email": true}`` — a new setup link (P-04-T04), emailed to
  the contact's billing people unless ``email`` is false; its URL is answered once.
  ``contacts.contacts.manage``.
- ``POST payment-methods/<id>/remove`` — detach at Stripe and mark removed (``remove_mandate``).
  ``contacts.contacts.manage``.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.permissions import CONTACTS_MANAGE, CONTACTS_VIEW
from numo9.orgsettings.locks import acting_user
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .api import READ, WRITE
from .mandates import methods_offered, remove_mandate, send_setup_link
from .models import AutoCollection, PaymentMandate
from .preferences import auto_collect_setting
from .preferences_api import _contact, _contacts


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


def mandate_row(row: PaymentMandate) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "method": row.method,
        "status": row.status,
        "display_last4": row.display_last4,
        "bank_name": row.bank_name,
        "authorized_at": _iso(row.authorized_at),
        "ended_at": _iso(row.revoked_at),
        "ended_reason": row.revoked_reason,
        "setup_expires_at": _iso(row.setup_expires_at),
    }


def collection_row(row: AutoCollection) -> dict[str, Any]:
    from numo9.sales.current import current_number

    return {
        "invoice": str(row.invoice.public_id),
        "number": current_number(row.invoice),
        "amount": f"{row.invoice.total:.2f}",
        "status": row.status,
        "attempts": row.attempts,
        "next_attempt_on": _iso(row.next_attempt_on),
        "last_error": row.last_error,
        "stop_reason": row.stop_reason,
    }


def summary(contact: Any) -> dict[str, Any]:
    from .intents import payable_gateway

    organisation = current_org()
    gateway = payable_gateway(organisation)
    mandates = PaymentMandate.objects.filter(contact=contact, deleted_at__isnull=True)
    shown = [
        m for m in mandates.order_by("-created_at") if m.status != "setup_pending" or m.is_live_link
    ][:10]
    collections = (
        AutoCollection.objects.filter(invoice__contact=contact)
        .select_related("invoice")
        .order_by("-created_at")[:10]
    )
    return {
        "available": gateway is not None and bool(methods_offered(gateway)),
        "methods": methods_offered(gateway),
        "mandates": [mandate_row(m) for m in shown],
        "auto_collect": auto_collect_setting(organisation, contact=contact),
        "collections": [collection_row(c) for c in collections],
    }


class PaymentMethodsView(APIView):
    queryset = _contacts()

    @requires_permission(CONTACTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="contact_payment_methods",
        summary="A contact's payment methods on file and automatic collections",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(summary(_contact(public_id)))


class SetupLinkSerializer(serializers.Serializer[Any]):
    email = serializers.BooleanField(required=False, default=True)


class SetupLinkView(APIView):
    queryset = _contacts()

    @requires_permission(CONTACTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contact_payment_method_setup_link",
        summary="Send (or copy) a setup link for automatic payments; the URL is answered once",
        request=SetupLinkSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        contact = _contact(public_id)
        payload = SetupLinkSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        mandate, url = send_setup_link(
            contact, acting_user(), email=payload.validated_data["email"]
        )
        return Response(
            {"mandate": mandate_row(mandate), "url": url, **summary(contact)}, status=201
        )


class RemoveMandateView(APIView):
    queryset = _contacts()

    @requires_permission(CONTACTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contact_payment_method_remove",
        summary="Remove a payment method on file (detached at Stripe)",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any, mandate_id: Any) -> Response:
        contact = _contact(public_id)
        row = PaymentMandate.objects.filter(public_id=mandate_id, contact=contact).first()
        if row is None:
            raise NotFound
        remove_mandate(row, acting_user())
        return Response(summary(contact))
