"""Online payments on an invoice, organisation side (P-02-T15), under
``/api/v1/o/<org>/invoices/<invoice>/online-payments`` — feature ``accounting.online_payments``.

- ``GET online-payments`` — the invoice's chain pay link (D-08-T08: status, URL, QR preview,
  views), its online payments (date, masked method, amount, status, the revision they paid,
  failure message, receipt number), what is pending (PAD, not deducted from the amount due), its
  pay links (hint, created, expiry, partial, revoked, views, last viewed) and whether online
  payment is available. ``sales.invoices.view``. ``POST online-payments/links/chain`` — a new
  chain link after the last one was revoked (``sales.invoices.send``).
- ``POST online-payments/links`` ``{"expires_at"?, "allow_partial"?}`` — a new pay link; the URL
  is answered **once** (only the token's hash is kept). ``POST …/links/<id>/revoke`` — the link
  then shows "expired"; ``POST …/links/<id>/regenerate`` — revoke and issue a new one with the same
  settings (new URL once). ``sales.invoices.send``. Audit events ``payments.paylink.*``.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.audit.service import record
from numo9.catalogue.drf import requires_feature
from numo9.orgsettings.locks import acting_user
from numo9.rbac.drf import requires_permission
from numo9.sales.permissions import INVOICES_SEND, INVOICES_VIEW
from numo9.tenancy.context import current_org

from .api import READ, WRITE
from .intents import payable_gateway
from .models import InvoicePayLink, OnlinePayment
from .pad import pending_online
from .paylinks import issue_link, pay_url, regenerate, revoke_link


def _invoice(public_id: Any) -> Any:
    from numo9.sales.models import Invoice

    found = Invoice.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    if found is None:
        raise NotFound
    return found


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


def link_row(link: InvoicePayLink) -> dict[str, Any]:
    return {
        "id": str(link.public_id),
        "hint": link.token_hint,
        "created_at": _iso(link.created_at),
        "expires_at": _iso(link.expires_at),
        "allow_partial": link.allow_partial,
        "chain": link.is_chain,
        "revoked_at": _iso(link.revoked_at),
        "active": not link.is_revoked and not link.is_expired(),
        "views": link.views,
        "last_viewed_at": _iso(link.last_viewed_at),
    }


def payment_row(payment: OnlinePayment) -> dict[str, Any]:
    return {
        "id": str(payment.public_id),
        "created_at": _iso(payment.created_at),
        "succeeded_at": _iso(payment.succeeded_at),
        "method": payment.method,
        "method_detail": payment.method_detail,
        "amount": f"{payment.amount:.2f}",
        "currency": payment.currency,
        "status": payment.status,
        "revision": payment.revision.number_display,
        "failure_message": payment.failure_message,
        "receipt_number": payment.receipt_number,
    }


def chain_summary(invoice: Any, available: bool) -> dict[str, Any]:
    """The invoice's chain pay link for the invoice page (D-08-T08): ``status`` — ``active`` (URL,
    QR preview, views), ``unavailable`` (online payments not active), ``none`` (not posted, or
    void), ``not_included`` (turned off, T06), ``paid`` (nothing owing), ``revoked`` (its link was
    revoked: "Create pay link" issues a new chain link)."""
    from numo9.sales.current import open_balance

    from .chain import OPEN, chain_link, chain_url, ensure_chain_link, was_revoked
    from .preferences import include_pay_link
    from .qr import qr_svg

    empty: dict[str, Any] = {"url": None, "qr_svg": None, "views": 0, "last_viewed_at": None}
    if not available:
        return {"status": "unavailable", **empty}
    if invoice.status not in (*OPEN, "paid") or not invoice.current_revision_id:
        return {"status": "none", **empty}
    if not include_pay_link(invoice):
        return {"status": "not_included", **empty}
    if open_balance(invoice) <= 0:
        return {"status": "paid", **empty}
    link = chain_link(invoice)
    if link is None:
        if was_revoked(invoice):
            return {"status": "revoked", **empty}
        link = ensure_chain_link(invoice)
    url = chain_url(link) if link is not None else ""
    if not url or link is None:
        return {"status": "unavailable", **empty}
    return {
        "status": "active",
        "id": str(link.public_id),
        "url": url,
        "qr_svg": str(qr_svg(url, "160px", _("QR code: pay this invoice online"))),
        "views": link.views,
        "last_viewed_at": _iso(link.last_viewed_at),
    }


def summary(invoice: Any) -> dict[str, Any]:
    payments = OnlinePayment.objects.filter(invoice=invoice).select_related("revision")
    links = InvoicePayLink.objects.filter(invoice=invoice, deleted_at__isnull=True)
    available = payable_gateway(current_org()) is not None
    from .models import AutoCollection

    collection = AutoCollection.objects.filter(invoice=invoice).first()
    return {
        "available": available,
        "chain": chain_summary(invoice, available),
        # P-04-T10: the automatic collection of the invoice, if any
        "collection": None
        if collection is None
        else {
            "status": collection.status,
            "attempts": collection.attempts,
            "next_attempt_on": _iso(collection.next_attempt_on),
            "last_error": collection.last_error,
            "stop_reason": collection.stop_reason,
        },
        "payments": [payment_row(p) for p in payments.order_by("-created_at")],
        "pending": pending_online(invoice),
        "links": [link_row(link) for link in links.order_by("-created_at")],
    }


def _audit(action: str, link: InvoicePayLink, **meta: Any) -> None:
    record(
        f"payments.paylink.{action}",
        obj=link,
        object_label=f"…{link.token_hint}",
        meta={"invoice": str(link.invoice.public_id), **meta},
        actor=acting_user(),
    )


def _invoices() -> Any:
    from numo9.sales.models import Invoice

    return Invoice._base_manager.none()


class OnlinePaymentsView(APIView):
    queryset = _invoices()

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="invoice_online_payments",
        summary="An invoice's online payments, pending PAD and pay links",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(summary(_invoice(public_id)))


class LinkSerializer(serializers.Serializer[Any]):
    expires_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    allow_partial = serializers.BooleanField(required=False, default=False)


class PayLinksView(APIView):
    queryset = _invoices()

    @requires_permission(INVOICES_SEND.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoice_pay_link_create",
        summary="Create a pay link (its URL is answered once)",
        request=LinkSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        found = _invoice(public_id)
        payload = LinkSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        link, token = issue_link(found, acting_user(), **payload.validated_data)
        _audit("created", link, allow_partial=link.allow_partial)
        return Response({"link": link_row(link), "url": pay_url(token)}, status=201)


class ChainLinkView(APIView):
    """``POST …/online-payments/links/chain`` — (re)create the invoice's chain pay link after it was
    revoked (D-08-T08); answers the page summary. ``sales.invoices.send``."""

    queryset = _invoices()

    @requires_permission(INVOICES_SEND.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoice_chain_link_create",
        summary="Create the invoice's chain pay link (emails, PDF and QR)",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .chain import ensure_chain_link

        found = _invoice(public_id)
        link = ensure_chain_link(found, acting_user())
        if link is not None:
            _audit("created", link, chain=True)
        return Response(summary(found))


class PayLinkActionView(APIView):
    queryset = InvoicePayLink._base_manager.none()

    @requires_permission(INVOICES_SEND.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoice_pay_link_action",
        summary="Revoke or regenerate a pay link",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(
        self, request: Request, org: Any, invoice_public_id: Any, public_id: Any, action: str
    ) -> Response:
        found = _invoice(invoice_public_id)
        row = InvoicePayLink.objects.filter(public_id=public_id, invoice=found).first()
        if row is None or action not in ("revoke", "regenerate"):
            raise NotFound
        if action == "revoke":
            revoked = revoke_link(row)
            _audit("revoked", revoked)
            return Response({"link": link_row(revoked), "url": None})
        fresh, token = regenerate(row, acting_user())
        _audit("regenerated", fresh, replaces=str(row.public_id))
        return Response({"link": link_row(fresh), "url": pay_url(token)})
