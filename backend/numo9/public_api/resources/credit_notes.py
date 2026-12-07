"""Credit notes, read only in v1 (W-01-T16, D-06)."""

from __future__ import annotations

from typing import Any

from django.db.models import Q, QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.sales.models import CreditNote, CreditNoteStatus
from numo9.sales.permissions import INVOICES_VIEW

from ..pagination import Filters, paginate
from ..views import PublicAPIView
from .base import list_parameters, money, one, page_of
from .documents import DocumentLineSerializer, document_line

READ = "accounting.credit_notes.read"
FILTERS = Filters(
    statuses={value: Q(status=value) for value in CreditNoteStatus.values},
    contact="contact__public_id",
)


class CreditNoteSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    number = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(choices=CreditNoteStatus.choices)
    contact_id = serializers.UUIDField()
    invoice_id = serializers.UUIDField(allow_null=True)
    date = serializers.DateField()
    currency = serializers.CharField()
    total = serializers.CharField()
    amount_applied = serializers.CharField()
    amount_refunded = serializers.CharField()
    remaining = serializers.CharField()
    lines = DocumentLineSerializer(many=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


def credit_note_body(note: CreditNote) -> dict[str, Any]:
    lines = note.lines.select_related("account", "tax_code", "item").order_by("position", "pk")
    return {
        "id": str(note.public_id),
        "number": note.number,
        "status": note.status,
        "contact_id": str(note.contact.public_id),
        "invoice_id": str(note.invoice.public_id) if note.invoice is not None else None,
        "date": note.date.isoformat(),
        "currency": note.currency,
        "total": money(note.total),
        "amount_applied": money(note.amount_applied),
        "amount_refunded": money(note.amount_refunded),
        "remaining": money(note.remaining),
        "lines": [document_line(line) for line in lines],
        "created_at": note.created_at.isoformat(),
        "updated_at": note.updated_at.isoformat(),
    }


def _rows() -> QuerySet[CreditNote]:
    return CreditNote.objects.filter(deleted_at__isnull=True).select_related("contact", "invoice")


class CreditNoteList(PublicAPIView):
    queryset = CreditNote._base_manager.none()
    required_scope = "accounting:read"

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="credit_notes_list",
        summary="Credit notes",
        parameters=list_parameters(list(CreditNoteStatus.values), contact=True),
        responses={200: page_of(CreditNoteSerializer, "CreditNote")},
        tags=["Credit notes"],
    )
    def get(self, request: Request) -> Response:
        return paginate(request, _rows(), credit_note_body, FILTERS)


class CreditNoteDetail(PublicAPIView):
    queryset = CreditNote._base_manager.none()
    required_scope = "accounting:read"

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="credit_notes_get",
        summary="One credit note",
        responses={200: CreditNoteSerializer},
        tags=["Credit notes"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return Response(credit_note_body(one(_rows(), public_id)))
