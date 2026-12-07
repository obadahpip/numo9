"""Payments received (W-01-T16, D-05): list, read, record and allocate — the web app's receipt
services (``numo9.sales.receipts.receive_payment``, ``allocations.allocate``): Dr bank / Cr AR,
allocated to the invoices given (or auto-allocated oldest due first when ``allocations`` is left
out; ``[]`` keeps it all as a customer credit). What no invoice takes stays a customer credit.
Every invoice's amount due goes down by exactly what was allocated to it. An allocation can be
removed (``unallocate``, with a reason) and the money allocated again (``allocate``).
"""

from __future__ import annotations

from typing import Any

from django.db.models import Q, QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.ledger.models import LedgerError
from numo9.rbac.drf import requires_permission
from numo9.sales import allocations as allocating
from numo9.sales import receipts
from numo9.sales.models import CustomerPayment, PaymentStatus
from numo9.sales.payments_api import (
    AllocateSerializer,
    UnallocateSerializer,
    _allocation_of,
    _bank_account,
    _credit_left,
    _customer,
    _plan,
)
from numo9.sales.payments_api import PaymentSerializer as InternalPaymentIn
from numo9.sales.permissions import PAYMENTS_VIEW, PAYMENTS_WRITE

from ..pagination import Filters, paginate
from ..views import PublicAPIView
from .base import list_parameters, money, one, page_of
from .documents import refusal

READ, WRITE = "accounting.payments_received.read", "accounting.payments_received.write"
FILTERS = Filters(
    statuses={value: Q(status=value) for value in PaymentStatus.values},
    contact="contact__public_id",
)


class AllocationOutSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    invoice_id = serializers.UUIDField()
    invoice_number = serializers.CharField()
    date = serializers.DateField()
    amount = serializers.CharField()
    removed_at = serializers.DateTimeField(allow_null=True)


class PaymentSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=PaymentStatus.choices)
    contact_id = serializers.UUIDField()
    bank_account_id = serializers.UUIDField()
    date = serializers.DateField()
    amount = serializers.CharField()
    allocated = serializers.CharField()
    unallocated = serializers.CharField()
    credit = serializers.CharField(help_text="Kept as a customer credit")
    currency = serializers.CharField()
    reference = serializers.CharField(allow_blank=True)
    allocations = AllocationOutSerializer(many=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class PaymentInSerializer(InternalPaymentIn):
    """Record a payment: customer, bank account, date, amount, optional allocations."""

    # The internal field's default "" contradicts its own pattern in the public document
    # (T30 lint); left out, the bank account's currency is used, as before.
    currency = serializers.RegexField(r"^[A-Za-z]{3}$", required=False)


def payment_body(payment: CustomerPayment) -> dict[str, Any]:
    allocations = payment.allocations.select_related("invoice", "invoice__current_revision")
    return {
        "id": str(payment.public_id),
        "status": payment.status,
        "contact_id": str(payment.contact.public_id),
        "bank_account_id": str(payment.bank_account.public_id),
        "date": payment.date.isoformat(),
        "amount": money(payment.amount),
        "allocated": money(payment.allocated),
        "unallocated": money(allocating.available(payment)),
        "credit": money(_credit_left(payment)),
        "currency": payment.currency,
        "reference": payment.reference,
        "allocations": [
            {
                "id": str(a.public_id),
                "invoice_id": str(a.invoice.public_id),
                "invoice_number": (
                    a.invoice.current_revision.number_display
                    if a.invoice.current_revision_id and a.invoice.current_revision
                    else ""
                )
                or a.invoice.number,
                "date": a.date.isoformat(),
                "amount": money(a.amount),
                "removed_at": a.reversed_at.isoformat() if a.reversed_at else None,
            }
            for a in allocations.order_by("date", "pk")
        ],
        "created_at": payment.created_at.isoformat(),
        "updated_at": payment.updated_at.isoformat(),
    }


def _rows() -> QuerySet[CustomerPayment]:
    return CustomerPayment.objects.filter(deleted_at__isnull=True).select_related(
        "contact", "bank_account"
    )


class PaymentList(PublicAPIView):
    queryset = CustomerPayment._base_manager.none()
    required_scope = {"GET": "accounting:read", "POST": "accounting:write"}

    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_list",
        summary="Payments received",
        parameters=list_parameters(list(PaymentStatus.values), contact=True),
        responses={200: page_of(PaymentSerializer, "Payment")},
        tags=["Payments"],
    )
    def get(self, request: Request) -> Response:
        return paginate(request, _rows(), payment_body, FILTERS)

    @requires_permission(PAYMENTS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_create",
        summary="Record and post a payment received, allocated to invoices",
        request=PaymentInSerializer,
        responses={201: PaymentSerializer},
        tags=["Payments"],
    )
    def post(self, request: Request) -> Response:
        incoming = PaymentInSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        customer = _customer(data["customer"])
        bank = _bank_account(data["bank_account"])
        plan = None if data.get("allocations") is None else _plan(data["allocations"])
        try:
            made = receipts.receive_payment(
                customer,
                bank,
                data["date"],
                data["amount"],
                self.require_principal().user,
                allocations=plan,
                reference=data["reference"],
                exchange_rate=data.get("exchange_rate"),
                currency=data.get("currency") or "",
                bank_amount=data.get("bank_amount"),
            )
        except LedgerError as error:
            return refusal(request, error)
        return Response(payment_body(one(_rows(), made.public_id)), status=201)


class PaymentDetail(PublicAPIView):
    queryset = CustomerPayment._base_manager.none()
    required_scope = "accounting:read"

    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_get",
        summary="One payment with its allocations",
        responses={200: PaymentSerializer},
        tags=["Payments"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return Response(payment_body(one(_rows(), public_id)))


class PaymentAllocate(PublicAPIView):
    queryset = CustomerPayment._base_manager.none()
    required_scope = "accounting:write"

    @requires_permission(PAYMENTS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_allocate",
        summary="Allocate what the payment has unallocated to invoices",
        request=AllocateSerializer,
        responses={200: PaymentSerializer},
        tags=["Payments"],
    )
    def post(self, request: Request, public_id: Any) -> Response:
        payment = one(_rows(), public_id)
        incoming = AllocateSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        plan = _plan(incoming.validated_data["allocations"])
        try:
            allocating.allocate(payment, plan, self.require_principal().user)
        except LedgerError as error:
            return refusal(request, error)
        return Response(payment_body(one(_rows(), public_id)))


class PaymentUnallocate(PublicAPIView):
    queryset = CustomerPayment._base_manager.none()
    required_scope = "accounting:write"

    @requires_permission(PAYMENTS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_unallocate",
        summary="Remove one allocation (the money comes back to the payment, unallocated)",
        request=UnallocateSerializer,
        responses={200: PaymentSerializer},
        tags=["Payments"],
    )
    def post(self, request: Request, public_id: Any) -> Response:
        from numo9.sales import payment_changes as changes

        payment = one(_rows(), public_id)
        incoming = UnallocateSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        allocation = _allocation_of(payment, data["allocation"])
        try:
            changes.unallocate_payment(
                allocation, self.require_principal().user, reason=data["reason"]
            )
        except LedgerError as error:
            return refusal(request, error)
        return Response(payment_body(one(_rows(), public_id)))
