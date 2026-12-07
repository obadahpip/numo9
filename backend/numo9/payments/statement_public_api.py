"""Public statement pay-page endpoints (D-08-T07), under
``/api/v1/public/statement-pay/<token>`` — no sign-in: the derived link token is the credential.

The same shape as the invoice pay page (``public_api``, P-02-T11) so the pay page UI is shared,
with ``kind: "statement"``: the "invoice" face lists the contact's open invoices **oldest due
first** (number, due date, balance) and their total; partial payments are allowed (they pay the
oldest first). ``GET`` page · ``POST intent {amount?}`` · ``POST confirm {payment}`` (409
``payments.pay.revision_changed`` when an invoice changed or was paid meanwhile — nothing
charged) · ``GET status?payment=`` · ``GET receipt?payment=``. Minimal data: invoice numbers, dates
and balances only; rate limit 30 / minute per address and link.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.rbac.drf import PUBLIC, requires_permission
from numo9.tenancy.context import org_context

from .intents import RevisionChanged, check_before_confirm, methods_for, payable_gateway
from .models import OnlinePayment, OnlinePaymentStatus, StatementPayLink
from .public_api import _is_uuid, _money, _Public, rate_limited
from .statement_links import StatementState, prepare_statement_intent, resolve_statement


def _state(token: str) -> StatementState:
    state = resolve_statement(token)
    if state.state == "not_found":
        raise NotFound(_("This payment link isn't valid."))
    return state


def _pending(state: StatementState) -> dict[str, Any]:
    from django.db.models import Count, Sum

    rows = OnlinePayment.objects.filter(
        statement_link=state.link, status=OnlinePaymentStatus.PROCESSING
    ).aggregate(count=Count("id"), amount=Sum("amount"))
    return {"count": int(rows["count"] or 0), "amount": _money(rows["amount"])}


def statement_page(state: StatementState) -> dict[str, Any]:
    from numo9.orgsettings.service import get_settings
    from numo9.sales.current import current_number

    link = state.link
    if link is None:
        raise NotFound(_("This payment link isn't valid."))
    organisation = link.organisation
    with org_context(organisation):
        org_settings = get_settings(organisation)
        body: dict[str, Any] = {
            "kind": "statement",
            "state": state.state,
            "organisation": {
                "name": org_settings.legal_name or org_settings.display_name or organisation.name
            },
            "redirect": False,
            "allow_partial": True,
            "invoice": None,
            "superseded": None,
            "payment": None,
        }
        if state.state == "revoked":
            return body
        total = _money(state.balance)
        body["invoice"] = {
            "number": "",
            "date": timezone.localdate().isoformat(),
            "due_date": None,
            "currency": state.currency,
            "customer": link.contact.display_name,
            "lines": [
                {
                    "description": _("Invoice %(number)s, due %(due)s")
                    % {
                        "number": current_number(invoice),
                        "due": invoice.due_date.isoformat() if invoice.due_date else "—",
                    },
                    "quantity": "1",
                    "unit_price": _money(balance),
                    "amount": _money(balance),
                }
                for invoice, balance in state.items
            ],
            "subtotal": total,
            "taxes": [],
            "total": total,
            "paid": "0.00",
            "balance": total,
        }
        gateway = payable_gateway(organisation) if state.payable else None
        methods = methods_for(gateway, state.currency) if gateway is not None else []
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


def _payment(state: StatementState, value: Any) -> OnlinePayment:
    link = state.link
    if link is None:
        raise NotFound(_("This payment link isn't valid."))
    with org_context(link.organisation):
        found: OnlinePayment | None = OnlinePayment.objects.filter(
            public_id=str(value or "") if _is_uuid(value) else None, statement_link=link
        ).first()
    if found is None:
        raise NotFound(_("That payment isn't on this statement."))
    return found


class StatementPayPageView(_Public):
    queryset = StatementPayLink._base_manager.none()  # type: ignore[assignment]

    @requires_permission(PUBLIC)  # the derived link token is the credential
    @extend_schema(
        operation_id="public_statement_pay_page",
        summary="Public pay page of a statement pay link (open invoices, oldest due first)",
        responses={200: OpenApiTypes.OBJECT, 404: None, 429: None},
    )
    def get(self, request: Request, token: str) -> Response:
        if (limited := rate_limited(request, token)) is not None:
            return limited
        state = _state(token)
        if state.link is not None:
            StatementPayLink._base_manager.filter(pk=state.link.pk).update(
                views=state.link.views + 1, last_viewed_at=timezone.now()
            )
        return Response(statement_page(state))


class StatementPayIntentView(_Public):
    queryset = StatementPayLink._base_manager.none()  # type: ignore[assignment]

    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="public_statement_pay_intent",
        summary="Create (or return) the PaymentIntent for the statement's open invoices",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: None, 409: None, 503: None},
    )
    def post(self, request: Request, token: str) -> Response:
        if (limited := rate_limited(request, token)) is not None:
            return limited
        state = _state(token)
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
        payment, secret = prepare_statement_intent(state, amount)
        return Response(
            {
                "payment": str(payment.public_id),
                "client_secret": secret,
                "amount": _money(payment.amount),
                "currency": payment.currency,
            }
        )


class StatementPayConfirmView(_Public):
    queryset = StatementPayLink._base_manager.none()  # type: ignore[assignment]

    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="public_statement_pay_confirm",
        summary="Re-check the statement's open invoices right before the payer confirms",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, token: str) -> Response:
        if (limited := rate_limited(request, token)) is not None:
            return limited
        state = _state(token)
        value = request.data.get("payment") if isinstance(request.data, dict) else None
        payment = _payment(state, value)
        try:
            check_before_confirm(payment)
        except RevisionChanged as changed:
            body = {
                "code": changed.get_codes(),
                "detail": str(changed.detail),
                "page": statement_page(resolve_statement(token)),
            }
            return Response(body, status=status.HTTP_409_CONFLICT)
        return Response({"ok": True})


class StatementPayStatusView(_Public):
    queryset = StatementPayLink._base_manager.none()  # type: ignore[assignment]

    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="public_statement_pay_status",
        summary="Status of an online payment of this statement",
        responses={200: OpenApiTypes.OBJECT, 404: None},
    )
    def get(self, request: Request, token: str) -> Response:
        if (limited := rate_limited(request, token)) is not None:
            return limited
        state = _state(token)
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


class StatementPayReceiptView(_Public):
    queryset = StatementPayLink._base_manager.none()  # type: ignore[assignment]

    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="public_statement_pay_receipt",
        summary="The stored receipt PDF of an online payment of this statement",
        responses={(200, "application/pdf"): OpenApiTypes.BINARY, 404: None},
    )
    def get(self, request: Request, token: str) -> HttpResponse:
        from numo9.files.storage import open_object

        if (limited := rate_limited(request, token)) is not None:
            return limited
        state = _state(token)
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
