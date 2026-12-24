"""Public pay-page endpoints (P-02-T11), under ``/api/v1/public/pay/<token>`` (the plan's
``/api/public/pay/<token>/``, under ``/api/v1`` so the reverse proxy and the dev rewrites route it
like the rest of the API) — no sign-in: the random link token is the credential (hashed in the
database, P-02-T02).

- ``GET pay/<token>`` — the page's data: state (payable, paid, void, expired, revoked; 404 for an
  unknown token), the organisation's legal name, the invoice face (current revision number, date,
  due date, currency, lines, subtotal, taxes, total, paid, balance due), the revision banner
  (updated from → to, when), whether partial payments are allowed, whether online payment is
  available now (``unavailable_reason`` otherwise) and what Stripe.js needs (publishable key,
  connected account, methods). ``?revision=<n>`` naming a superseded revision → ``redirect``
  true (the page answers 302). Counts the view.
- ``POST pay/<token>/intent`` ``{"amount"?}`` — the PaymentIntent (P-02-T05; the same one again for
  the same revision and balance): ``{payment, client_secret, amount, currency}``.
- ``POST pay/<token>/confirm`` ``{"payment"}`` — the pre-confirm check (P-02-T06): 200 or 409
  ``payments.pay.revision_changed`` with the refreshed page data (no charge).
- ``GET pay/<token>/status?payment=<id>`` — the payment's status (and the receipt number once
  issued) for the live status region; ``GET pay/<token>/receipt?payment=<id>`` — the stored receipt
  PDF (the same file as in the organisation's Documents).

**Minimal data**: nothing beyond the invoice face — no customer address, email or other invoices,
no internal ids (only public ids), never card or bank details (they stay with Stripe).
**Rate limit**: 30 requests a minute per client address and link (429 with ``Retry-After``).
"""

from __future__ import annotations

import time
from decimal import Decimal, InvalidOperation
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.audit.context import client_ip
from numo9.rbac.drf import PUBLIC, RequiresPermission, requires_permission
from numo9.tenancy.context import org_context

from .intents import (
    RevisionChanged,
    check_before_confirm,
    methods_for,
    payable_gateway,
    prepare_intent,
)
from .models import InvoicePayLink, OnlinePayment
from .paylinks import hash_token
from .resolver import PayLinkState, resolve

RATE_LIMIT = 30
RATE_WINDOW = 60


def _money(value: Any) -> str:
    return f"{Decimal(value or 0):.2f}"


def rate_limited(request: Request, token: str) -> Response | None:
    """Fixed window of ``RATE_WINDOW`` seconds per client address and link."""
    address = client_ip(request) or "unknown"
    window = int(time.time() // RATE_WINDOW)
    key = f"payments:paylimit:{address}:{hash_token(token)[:16]}:{window}"
    added = cache.add(key, 1, RATE_WINDOW + 5)
    count = 1 if added else cache.incr(key)
    if count > RATE_LIMIT:
        retry = RATE_WINDOW - int(time.time()) % RATE_WINDOW
        response = Response(
            {
                "code": "payments.pay.rate_limited",
                "detail": _("Too many requests. Try again in a minute."),
            },
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )
        response["Retry-After"] = str(retry)
        return response
    return None


def _face(state: PayLinkState) -> dict[str, Any]:
    from numo9.sales.pdf import invoice_context

    invoice, revision = state.invoice, state.revision
    context = invoice_context(invoice)
    return {
        "number": revision.number_display if revision else invoice.number,
        "date": invoice.date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "currency": invoice.currency,
        "customer": invoice.contact.display_name,
        "lines": [
            {
                "description": line["description"],
                "quantity": line["quantity"],
                "unit_price": _money(line["unit"]),
                "amount": _money(line["amount"]),
            }
            for line in context["lines"]
        ],
        "subtotal": _money(context["subtotal"]),
        "taxes": [
            {"name": str(t["name"]), "amount": _money(t["amount"])} for t in context["taxes"]
        ],
        "total": _money(revision.total if revision else invoice.total),
        "paid": _money(state.paid),
        "balance": _money(state.balance),
    }


def page_data(state: PayLinkState) -> dict[str, Any]:
    from numo9.orgsettings.service import get_settings

    link = state.link
    if link is None:
        raise NotFound(_("This payment link isn't valid."))
    organisation = link.organisation
    with org_context(organisation):
        org_settings = get_settings(organisation)
        body: dict[str, Any] = {
            "state": state.state,
            "organisation": {
                "name": org_settings.legal_name or org_settings.display_name or organisation.name
            },
            "redirect": state.redirect,
            "allow_partial": link.allow_partial,
            "invoice": None,
            "superseded": None,
            "payment": None,
        }
        if state.invoice is None or state.state in ("revoked", "expired", "draft"):
            return body
        body["invoice"] = _face(state)
        if state.superseded_from is not None and state.revision is not None:
            body["superseded"] = {
                "from": state.superseded_from.number_display,
                "to": state.revision.number_display,
                "on": timezone.localdate(state.revision.created_at).isoformat(),
            }
        gateway = payable_gateway(organisation) if state.payable else None
        methods = methods_for(gateway, state.invoice.currency) if gateway is not None else []
        body["payment"] = {
            "available": gateway is not None and bool(methods),
            "unavailable_reason": (
                ""
                if gateway is not None and methods
                else _("Online payment isn't available for this invoice right now.")
            ),
            "publishable_key": getattr(settings, "STRIPE_PUBLISHABLE_KEY", ""),
            "stripe_account": gateway.stripe_account_id if gateway is not None else "",
            "methods": methods,
            "wallets": bool(gateway and "wallets" in (gateway.methods_enabled or [])),
            "pending": _pending(state),
        }
    return body


def _pending(state: PayLinkState) -> dict[str, Any]:
    from .pad import pending_online

    return pending_online(state.invoice)


def _state(request: Request, token: str) -> PayLinkState:
    revision = request.query_params.get("revision")
    number = int(revision) if revision and revision.isdigit() else None
    state = resolve(token, number)
    if state.state == "not_found":
        raise NotFound(_("This payment link isn't valid."))
    return state


def _payment(state: PayLinkState, value: Any) -> OnlinePayment:
    with org_context(state.link.organisation):  # type: ignore[union-attr]
        found: OnlinePayment | None = OnlinePayment.objects.filter(
            public_id=str(value or "") if _is_uuid(value) else None,
            invoice=state.invoice,
        ).first()
    if found is None:
        raise NotFound(_("That payment isn't on this invoice."))
    return found


def _is_uuid(value: Any) -> bool:
    import uuid

    try:
        uuid.UUID(str(value))
    except (TypeError, ValueError):
        return False
    return True


class _Public(APIView):
    permission_classes = [RequiresPermission, AllowAny]
    authentication_classes: list[Any] = []
    queryset = InvoicePayLink._base_manager.none()


class PayPageView(_Public):
    @requires_permission(PUBLIC)  # the random link token is the credential
    @extend_schema(
        operation_id="public_pay_page",
        summary="Public pay page data of an invoice pay link (current revision, balance, state)",
        responses={200: OpenApiTypes.OBJECT, 404: None, 429: None},
    )
    def get(self, request: Request, token: str) -> Response:
        if (limited := rate_limited(request, token)) is not None:
            return limited
        state = _state(request, token)
        if state.link is not None:
            InvoicePayLink._base_manager.filter(pk=state.link.pk).update(
                views=state.link.views + 1, last_viewed_at=timezone.now()
            )
        return Response(page_data(state))


class PayIntentView(_Public):
    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="public_pay_intent",
        summary="Create (or return) the PaymentIntent for the invoice's current balance",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: None, 409: None, 503: None},
    )
    def post(self, request: Request, token: str) -> Response:
        if (limited := rate_limited(request, token)) is not None:
            return limited
        state = _state(request, token)
        raw = request.data.get("amount") if isinstance(request.data, dict) else None
        amount = None
        if raw not in (None, ""):
            try:
                amount = Decimal(str(raw))
            except InvalidOperation:
                return Response(
                    {"amount": [_("Enter an amount like 250.00.")]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        payment, secret = prepare_intent(state, amount)
        return Response(
            {
                "payment": str(payment.public_id),
                "client_secret": secret,
                "amount": _money(payment.amount),
                "currency": payment.currency,
            }
        )


class PayConfirmView(_Public):
    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="public_pay_confirm",
        summary="Re-check revision and balance right before the payer confirms (no charge)",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, token: str) -> Response:
        if (limited := rate_limited(request, token)) is not None:
            return limited
        state = _state(request, token)
        value = request.data.get("payment") if isinstance(request.data, dict) else None
        payment = _payment(state, value)
        try:
            check_before_confirm(payment)
        except RevisionChanged as changed:
            body = {
                "code": changed.get_codes(),
                "detail": str(changed.detail),
                "page": page_data(resolve(token)),
            }
            return Response(body, status=status.HTTP_409_CONFLICT)
        return Response({"ok": True})


class PayStatusView(_Public):
    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="public_pay_status",
        summary="Status of an online payment of this invoice (live region; receipt when issued)",
        responses={200: OpenApiTypes.OBJECT, 404: None},
    )
    def get(self, request: Request, token: str) -> Response:
        if (limited := rate_limited(request, token)) is not None:
            return limited
        state = _state(request, token)
        payment = _payment(state, request.query_params.get("payment"))
        return Response(
            {
                "status": payment.status,
                "amount": _money(payment.amount),
                "currency": payment.currency,
                "method": payment.method_detail or payment.method,
                "failure_message": payment.failure_message,
                "receipt_number": payment.receipt_number,
                "receipt_available": payment.receipt_document_id is not None,
                "paid_at": payment.succeeded_at.isoformat() if payment.succeeded_at else None,
                "balance": _money(state.balance),
            }
        )


class PayReceiptView(_Public):
    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="public_pay_receipt",
        summary="The stored receipt PDF of an online payment of this invoice",
        responses={(200, "application/pdf"): OpenApiTypes.BINARY, 404: None},
    )
    def get(self, request: Request, token: str) -> HttpResponse:
        from numo9.files.storage import open_object

        if (limited := rate_limited(request, token)) is not None:
            return limited
        state = _state(request, token)
        payment = _payment(state, request.query_params.get("payment"))
        with org_context(payment.organisation):
            document = payment.receipt_document
            if document is None:
                raise NotFound(_("The receipt isn't ready yet."))
            handle = open_object(document.file_key)
            try:
                data = handle.read()
            finally:
                handle.close()
        response = HttpResponse(data, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{document.name}"'
        response["Cache-Control"] = "private, no-store"
        return response
