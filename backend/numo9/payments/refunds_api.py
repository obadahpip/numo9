"""Refunds & disputes API (P-05-T07), under ``/api/v1/o/<org>/payments/…`` — the plan's
``/api/v1/payments/refunds/`` and ``/disputes/`` under the organisation prefix (tenant sweep).
Feature ``accounting.online_payments`` (read / write).

- ``GET payments/refunds`` — the organisation's refunds (newest first; ``?payment=``):
  payment, invoice, customer, amount, reason, status, source (Numo9 / Stripe dashboard), journal,
  posted on, reference. ``sales.invoices.view``.
- ``GET payments/refunds/preview?payment=<id>&amount=`` — the refund dialog: the payment (amount,
  method, refunded, refundable, status), the posting preview and whether this person may refund
  it (``can_refund`` with the reason when not). ``sales.invoices.view``.
- ``POST payments/refunds`` ``{"payment", "amount", "reason", "note", "request_key"}`` —
  ``refunds.refund``: 201 with the refund; refusals with their reason — 403 without
  ``payments.refund`` or **over the approval limit** (``approval.limit_exceeded`` naming who may
  approve), 409 PAD processing / disputed / not refundable, 400 over what's left.
- ``GET payments/disputes`` — open disputes first (by response deadline), then closed ones:
  amount, reason, status, ``evidence_due_by`` and ``days_left`` (the countdown), outcome, fee.
  ``sales.invoices.view``.
- ``GET payments/disputes/<id>`` — one dispute: the above + the evidence checklist, what was
  submitted, the postings (loss / reinstatement journals). ``sales.invoices.view``.
- ``POST payments/disputes/<id>/files`` (multipart ``file``) and ``POST …/submit`` ``{"note"}`` —
  ``payments.disputes.manage``.
"""

from __future__ import annotations

import math
from decimal import Decimal, InvalidOperation
from typing import Any, cast

from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.i18n.errors import CatalogueError
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.sales.permissions import INVOICES_VIEW
from numo9.tenancy.context import current_org

from . import evidence as evidence_service
from . import refunds as refund_service
from .api import READ, WRITE
from .models import NEEDS_RESPONSE, OnlinePayment, OnlineRefund, PaymentDispute, RefundReason
from .permissions import DISPUTES_MANAGE, REFUND


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


def _payment(public_id: Any) -> OnlinePayment:
    found: OnlinePayment | None
    try:
        found = (
            OnlinePayment.objects.filter(public_id=public_id)
            .select_related("invoice", "invoice__contact", "gateway", "d05_payment")
            .first()
        )
    except Exception:  # a malformed id
        found = None
    if found is None:
        raise NotFound
    return cast(OnlinePayment, found)


def _amount(value: Any) -> Decimal:
    try:
        return Decimal(str(value).replace(",", "").strip() or "0")
    except InvalidOperation:
        error = {"amount": [_("Enter an amount, e.g. 200.00.")]}
        raise serializers.ValidationError(error) from None


def refund_row(row: OnlineRefund) -> dict[str, Any]:
    payment = row.payment
    entry = row.journal_entry
    return {
        "id": str(row.public_id),
        "created_at": _iso(row.created_at),
        "payment": str(payment.public_id),
        "invoice": {"id": str(payment.invoice.public_id), "number": payment.invoice.number},
        "customer": payment.invoice.contact.display_name,
        "amount": f"{row.amount:.2f}",
        "currency": row.currency,
        "reason": row.reason,
        "reason_label": str(RefundReason(row.reason).label),
        "note": row.note,
        "status": row.status,
        "status_label": str(row.get_status_display()),
        "source": row.source,
        "stripe_refund": row.stripe_refund_id or "",
        "journal": entry.number if entry is not None else "",
        "posted_on": _iso(row.posted_on),
        "reference": row.reference,
        "failure_message": row.failure_message,
    }


def days_left(due: Any, now: Any = None) -> int | None:
    if due is None:
        return None
    seconds = float((due - (now or timezone.now())).total_seconds())
    return max(0, int(math.ceil(seconds / 86400)))


def dispute_row(row: PaymentDispute) -> dict[str, Any]:
    payment = row.payment
    return {
        "id": str(row.public_id),
        "created_at": _iso(row.created_at),
        "payment": str(payment.public_id),
        "invoice": {"id": str(payment.invoice.public_id), "number": payment.invoice.number},
        "customer": payment.invoice.contact.display_name,
        "stripe_dispute": row.stripe_dispute_id,
        "amount": f"{row.amount:.2f}",
        "currency": row.currency,
        "reason": row.reason,
        "status": row.status,
        "status_label": str(row.get_status_display()),
        "needs_response": row.needs_response,
        "evidence_due_by": _iso(row.evidence_due_by),
        "days_left": days_left(row.evidence_due_by) if row.needs_response else None,
        "evidence_submitted_at": _iso(row.evidence_submitted_at),
        "outcome": row.outcome,
        "fee": f"{row.fee:.2f}",
        "closed_at": _iso(row.closed_at),
        "loss_journal": row.loss_entry.number if row.loss_entry is not None else "",
        "reinstate_journal": row.reinstate_entry.number if row.reinstate_entry is not None else "",
    }


class RefundSerializer(serializers.Serializer[Any]):
    payment = serializers.UUIDField()
    amount = serializers.CharField()
    reason = serializers.ChoiceField(choices=RefundReason.choices, default=RefundReason.REQUESTED)
    note = serializers.CharField(required=False, allow_blank=True, max_length=255)
    request_key = serializers.CharField(required=False, allow_blank=True, max_length=64)


class RefundsView(APIView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_refunds_list",
        summary="The organisation's refunds of online payments",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = OnlineRefund.objects.select_related(
            "payment", "payment__invoice", "payment__invoice__contact", "journal_entry"
        )
        payment = request.query_params.get("payment")
        if payment:
            rows = rows.filter(payment=_payment(payment))
        found = [refund_row(r) for r in rows.order_by("-created_at", "-id")[:500]]
        return Response({"count": len(found), "refunds": found})

    @requires_permission(REFUND.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_refunds_create",
        summary="Refund an online payment (in full or in part) — Stripe refund and posting",
        request=RefundSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = RefundSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        made = refund_service.refund(
            _payment(values["payment"]),
            _amount(values["amount"]),
            request.user,
            reason=values["reason"],
            note=values.get("note") or "",
            request_key=values.get("request_key") or "",
        )
        return Response(refund_row(made), status=201)


class RefundPreviewView(APIView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_refunds_preview",
        summary="The refund dialog: payment, refundable amount, posting preview, permission",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        payment = _payment(request.query_params.get("payment"))
        left = refund_service.refundable(payment)
        wanted = _amount(request.query_params.get("amount") or left)
        reason = ""
        try:
            refund_service.check(payment, wanted, request.user)
        except CatalogueError as refused:
            reason = str(refused.detail)
        organisation = _organisation()
        return Response(
            {
                "payment": {
                    "id": str(payment.public_id),
                    "invoice": payment.invoice.number,
                    "customer": payment.invoice.contact.display_name,
                    "amount": f"{payment.amount:.2f}",
                    "currency": payment.currency,
                    "method": payment.method_detail or payment.method,
                    "status": payment.status,
                    "succeeded_at": _iso(payment.succeeded_at),
                    "refunded": f"{refund_service.refunded(payment):.2f}",
                    "refundable": f"{left:.2f}",
                },
                "amount": f"{wanted:.2f}",
                "preview": refund_service.preview(
                    payment, max(wanted, Decimal("0.01")), request.user
                ),
                "can_refund": not reason,
                "refused": reason,
                "may_refund": has_perm(request.user, organisation, REFUND.key),
            }
        )


def _organisation() -> Any:
    organisation = current_org()
    if organisation is None:
        raise NotFound
    return organisation


def _dispute(public_id: Any) -> PaymentDispute:
    found: PaymentDispute | None = (
        PaymentDispute.objects.filter(public_id=public_id)
        .select_related("payment", "payment__invoice", "payment__invoice__contact")
        .first()
    )
    if found is None:
        raise NotFound
    return found


class DisputesView(APIView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_disputes_list",
        summary="Disputes: needing a response first (deadline countdown), then the others",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = list(
            PaymentDispute.objects.select_related(
                "payment", "payment__invoice", "payment__invoice__contact", "loss_entry"
            )[:500]
        )
        rows.sort(
            key=lambda d: (
                d.status not in NEEDS_RESPONSE,
                d.evidence_due_by or timezone.now(),
                -d.pk,
            )
        )
        found = [dispute_row(d) for d in rows]
        return Response(
            {
                "count": len(found),
                "needs_response": sum(1 for d in rows if d.needs_response),
                "disputes": found,
            }
        )


class DisputeView(APIView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_dispute_detail",
        summary="One dispute: countdown, evidence checklist, what was submitted, postings",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _dispute(public_id)
        return Response(
            {
                **dispute_row(row),
                "checklist": evidence_service.checklist(row),
                "added": (row.evidence or {}).get("added") or [],
                "submitted_fields": (row.evidence or {}).get("fields") or [],
                "can_respond": row.needs_response
                and row.evidence_submitted_at is None
                and has_perm(request.user, _organisation(), DISPUTES_MANAGE.key),
            }
        )


class DisputeFileView(APIView):
    @requires_permission(DISPUTES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_dispute_add_file",
        summary="Add a file (PDF / PNG / JPG ≤ 5 MB) to the dispute's evidence",
        request=None,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        upload = request.FILES.get("file")
        if upload is None:
            raise serializers.ValidationError({"file": [_("Choose a file to add.")]})
        added = evidence_service.add_file(
            _dispute(public_id), str(upload.name), upload.read(), request.user
        )
        return Response(added, status=201)


class SubmitSerializer(serializers.Serializer[Any]):
    note = serializers.CharField(required=False, allow_blank=True, max_length=5000)


class DisputeSubmitView(APIView):
    @requires_permission(DISPUTES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_dispute_submit",
        summary="Submit the evidence pack to Stripe (once)",
        request=SubmitSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        data = SubmitSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        row = evidence_service.submit(
            _dispute(public_id), request.user, note=data.validated_data.get("note") or ""
        )
        return Response(dispute_row(row))
