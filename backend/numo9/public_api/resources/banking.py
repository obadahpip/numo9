"""Bank transactions, read only (W-01-T17, F): spend / receive money with their bank account by
id — never a bank account, transit or institution number."""

from __future__ import annotations

from typing import Any

from django.db.models import Q, QuerySet
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.banking.models import BankTransaction, BankTransactionKind, BankTransactionStatus
from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission

from ..pagination import Filters, paginate, parse_uuid
from ..views import PublicAPIView
from .base import list_parameters, money, one, page_of

READ, VIEW = "accounting.banking.read", "accounting.banking.view"
FILTERS = Filters(
    statuses={value: Q(status=value) for value in BankTransactionStatus.values},
    contact="contact__public_id",
)


class BankTransactionSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=BankTransactionKind.choices)
    status = serializers.ChoiceField(choices=BankTransactionStatus.choices)
    bank_account_id = serializers.UUIDField()
    bank_account_name = serializers.CharField()
    date = serializers.DateField()
    contact_id = serializers.UUIDField(allow_null=True)
    reference = serializers.CharField(allow_blank=True)
    subtotal = serializers.CharField()
    tax_total = serializers.CharField()
    total = serializers.CharField()
    currency = serializers.CharField()
    updated_at = serializers.DateTimeField()


def bank_transaction_body(row: BankTransaction) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "kind": row.kind,
        "status": row.status,
        "bank_account_id": str(row.bank_account.public_id),
        "bank_account_name": row.bank_account.display_name,
        "date": row.date.isoformat(),
        "contact_id": str(row.contact.public_id) if row.contact else None,
        "reference": row.reference,
        "subtotal": money(row.subtotal),
        "tax_total": money(row.tax_total),
        "total": money(row.total),
        "currency": row.bank_account.currency,
        "updated_at": row.updated_at.isoformat(),
    }


def _rows() -> QuerySet[BankTransaction]:
    return BankTransaction.objects.filter(deleted_at__isnull=True).select_related(
        "bank_account", "contact"
    )


class BankTransactionList(PublicAPIView):
    queryset = BankTransaction._base_manager.none()
    required_scope = "accounting:read"

    @requires_permission(VIEW)
    @requires_feature(READ)
    @extend_schema(
        operation_id="bank_transactions_list",
        summary="Bank transactions (spend and receive money)",
        parameters=[
            *list_parameters(list(BankTransactionStatus.values), contact=True),
            OpenApiParameter("bank_account_id", str),
        ],
        responses={200: page_of(BankTransactionSerializer, "BankTransaction")},
        tags=["Banking"],
    )
    def get(self, request: Request) -> Response:
        rows = _rows()
        extra: dict[str, Any] = {}
        account = parse_uuid(request.query_params, "bank_account_id")
        if account is not None:
            rows = rows.filter(bank_account__public_id=account)
            extra["bank_account_id"] = str(account)
        return paginate(request, rows, bank_transaction_body, FILTERS, extra)


class BankTransactionDetail(PublicAPIView):
    queryset = BankTransaction._base_manager.none()
    required_scope = "accounting:read"

    @requires_permission(VIEW)
    @requires_feature(READ)
    @extend_schema(
        operation_id="bank_transactions_get",
        summary="One bank transaction",
        responses={200: BankTransactionSerializer},
        tags=["Banking"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return Response(bank_transaction_body(one(_rows(), public_id)))
