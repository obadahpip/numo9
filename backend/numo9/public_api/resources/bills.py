"""Bills (W-01-T16, E-02): list, read, create drafts, approve — the web app's purchase services
(``numo9.purchases.api._resolve`` / ``_save``, ``bill_posting.approve`` with the A-03 limits)."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.ledger.models import LedgerError
from numo9.purchases.api import BillSerializer as InternalBillIn
from numo9.purchases.api import _attach, _resolve, _save
from numo9.purchases.models import Bill, BillStatus
from numo9.purchases.permissions import BILLS_APPROVE, BILLS_VIEW, BILLS_WRITE
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from ..pagination import Filters, paginate
from ..views import PublicAPIView
from .base import etag_of, list_parameters, money, one, page_of
from .documents import DocumentLineSerializer, document_line, refusal

READ, WRITE, APPROVE = "accounting.bills.read", "accounting.bills.write", "accounting.bills.approve"
FILTERS = Filters(
    statuses={value: Q(status=value) for value in BillStatus.values},
    contact="contact__public_id",
)


class BillSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    number = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(choices=BillStatus.choices)
    contact_id = serializers.UUIDField()
    contact_name = serializers.CharField()
    supplier_invoice_no = serializers.CharField(allow_blank=True)
    reference = serializers.CharField(allow_blank=True)
    date = serializers.DateField()
    due_date = serializers.DateField(allow_null=True)
    currency = serializers.CharField()
    subtotal = serializers.CharField()
    tax_total = serializers.CharField()
    total = serializers.CharField()
    amount_due = serializers.CharField()
    lines = DocumentLineSerializer(many=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class BillInSerializer(InternalBillIn):
    """A draft bill: supplier, dates, supplier invoice number, lines."""


def bill_body(bill: Bill) -> dict[str, Any]:
    lines = bill.lines.select_related("account", "tax_code", "item").order_by("position", "pk")
    return {
        "id": str(bill.public_id),
        "number": bill.number,
        "status": bill.status,
        "contact_id": str(bill.contact.public_id),
        "contact_name": bill.contact.display_name,
        "supplier_invoice_no": bill.supplier_invoice_no,
        "reference": bill.reference,
        "date": bill.date.isoformat(),
        "due_date": bill.due_date.isoformat() if bill.due_date else None,
        "currency": bill.currency,
        "subtotal": money(bill.subtotal),
        "tax_total": money(bill.tax_total),
        "total": money(bill.total),
        "amount_due": money(bill.amount_due),
        "lines": [document_line(line) for line in lines],
        "created_at": bill.created_at.isoformat(),
        "updated_at": bill.updated_at.isoformat(),
    }


def _rows() -> QuerySet[Bill]:
    return Bill.objects.filter(deleted_at__isnull=True).select_related("contact")


def _respond(bill: Bill, status: int = 200) -> Response:
    fresh = one(_rows(), bill.public_id)
    response = Response(bill_body(fresh), status=status)
    response["ETag"] = etag_of(fresh)
    return response


class BillList(PublicAPIView):
    queryset = Bill._base_manager.none()
    required_scope = {"GET": "accounting:read", "POST": "accounting:write"}

    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="bills_list",
        summary="Supplier bills",
        parameters=list_parameters(list(BillStatus.values), contact=True),
        responses={200: page_of(BillSerializer, "Bill")},
        tags=["Bills"],
    )
    def get(self, request: Request) -> Response:
        return paginate(request, _rows(), bill_body, FILTERS)

    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="bills_create",
        summary="Create a draft bill",
        request=BillInSerializer,
        responses={201: BillSerializer},
        tags=["Bills"],
    )
    def post(self, request: Request) -> Response:
        incoming = BillInSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        records = _resolve(values)
        try:
            with transaction.atomic():
                draft = Bill(organisation=current_org(), created_by=self.require_principal().user)
                bill = _save(draft, values, records)
                if values.get("document"):
                    _attach(bill, values["document"], request.user)
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return _respond(bill, 201)


class BillDetail(PublicAPIView):
    queryset = Bill._base_manager.none()
    required_scope = "accounting:read"

    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="bills_get",
        summary="One bill",
        responses={200: BillSerializer},
        tags=["Bills"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return _respond(one(_rows(), public_id))


class BillApprove(PublicAPIView):
    queryset = Bill._base_manager.none()
    required_scope = "accounting:write"

    @requires_permission(BILLS_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="bills_approve",
        summary="Approve and post a bill (approval limits apply)",
        request=None,
        responses={200: BillSerializer},
        tags=["Bills"],
    )
    def post(self, request: Request, public_id: Any) -> Response:
        from numo9.purchases.bill_posting import approve

        bill = one(_rows(), public_id)
        try:
            done = approve(bill, self.require_principal().user)
        except (LedgerError, DjangoValidationError) as error:
            return refusal(request, error)
        return _respond(done)
