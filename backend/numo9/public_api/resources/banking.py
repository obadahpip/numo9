"""Banking resources of the public API.

- Bank transactions, read only (W-01-T17, F): spend / receive money with their bank account by
  id — never a bank account, transit or institution number.
- Bank accounts, read (name, type, currency, last four digits) and **statement-line import**
  (W-02-T26): ``POST bank-accounts/<id>/statement-lines`` with ``bank_statements:write`` sends lines
  through F-02's ``BankStatementSource`` (``ApiStatementSource``; Numo9 Bank's installations
  ``numo9_bank``) — duplicates skipped exactly as for a statement file."""

from __future__ import annotations

from typing import Any

from django.db.models import Q, QuerySet
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.banking.models import (
    BankAccount,
    BankTransaction,
    BankTransactionKind,
    BankTransactionStatus,
)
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


# ---- bank accounts and statement lines (W-02-T26: Numo9 Bank through the public API) ----------

IMPORT_WRITE = "accounting.banking.write"


class BankAccountSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()
    type = serializers.CharField()
    currency = serializers.CharField()
    last4 = serializers.CharField(allow_blank=True, help_text="Last four digits, may be empty.")
    statement_balance = serializers.CharField(allow_null=True)
    statement_balance_date = serializers.DateField(allow_null=True)
    updated_at = serializers.DateTimeField()


def bank_account_body(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "name": row.display_name,
        "type": row.type,
        "currency": row.currency,
        "last4": row.account_last4 or "",
        "statement_balance": money(row.statement_balance),
        "statement_balance_date": (
            row.statement_balance_date.isoformat() if row.statement_balance_date else None
        ),
        "updated_at": row.updated_at.isoformat(),
    }


class BankAccountList(PublicAPIView):
    """Bank accounts: name, type, currency and last four digits — never the full account,
    transit or institution number."""

    queryset = BankAccount._base_manager.none()
    required_scope = "accounting:read"

    @requires_permission(VIEW)
    @requires_feature(READ)
    @extend_schema(
        operation_id="bank_accounts_list",
        summary="Bank accounts (name, currency, last four digits)",
        parameters=list_parameters(),
        responses={200: page_of(BankAccountSerializer, "BankAccount")},
        tags=["Banking"],
    )
    def get(self, request: Request) -> Response:
        rows = BankAccount.objects.pickable()
        return paginate(request, rows, bank_account_body, Filters())


class StatementLineIn(serializers.Serializer[Any]):
    date = serializers.DateField()
    amount = serializers.DecimalField(
        max_digits=15, decimal_places=2, help_text="Signed: positive = money in."
    )
    description = serializers.CharField(max_length=500, allow_blank=True, required=False)
    payee = serializers.CharField(max_length=255, allow_blank=True, required=False)
    reference = serializers.CharField(max_length=255, allow_blank=True, required=False)
    fitid = serializers.CharField(
        max_length=255,
        allow_blank=True,
        required=False,
        help_text="The bank's transaction id: the strongest duplicate key.",
    )
    balance = serializers.DecimalField(
        max_digits=15, decimal_places=2, required=False, allow_null=True
    )


class StatementLinesIn(serializers.Serializer[Any]):
    lines = StatementLineIn(many=True, allow_empty=False)

    def validate_lines(self, value: list[Any]) -> list[Any]:
        from numo9.banking.statements.api_source import MAX_LINES

        if len(value) > MAX_LINES:
            raise serializers.ValidationError(
                _("Send at most %(max)s lines per request.") % {"max": MAX_LINES}
            )
        return value


class StatementImportOut(serializers.Serializer[Any]):
    import_id = serializers.UUIDField()
    source = serializers.CharField()  # type: ignore[assignment]  # popped by the metaclass
    total = serializers.IntegerField()
    new = serializers.IntegerField()
    duplicate = serializers.IntegerField()
    error = serializers.IntegerField()


class StatementLinesImport(PublicAPIView):
    """Import statement lines into a bank account through ``BankStatementSource`` (F-02): the
    same duplicate rule as a statement file — sending the same lines again imports none. Lines
    are imported, never reconciled or posted."""

    queryset = BankAccount._base_manager.none()
    required_scope = "bank_statements:write"

    @requires_permission("accounting.banking.import")
    @requires_feature(IMPORT_WRITE)
    @extend_schema(
        operation_id="bank_statement_lines_import",
        summary="Import bank statement lines (duplicates skipped)",
        request=StatementLinesIn,
        responses={201: StatementImportOut},
        tags=["Banking"],
    )
    def post(self, request: Request, public_id: Any) -> Response:
        from numo9.banking.statements.api_source import (
            ApiStatementSource,
            Numo9BankStatementSource,
            SentLine,
            import_lines,
        )

        bank = one(BankAccount.objects.pickable(), public_id)
        incoming = StatementLinesIn(data=request.data)
        incoming.is_valid(raise_exception=True)
        lines = [
            SentLine(
                date=line["date"],
                amount=line["amount"],
                description=line.get("description", ""),
                payee=line.get("payee", ""),
                reference=line.get("reference", ""),
                fitid=line.get("fitid", ""),
                balance=line.get("balance"),
            )
            for line in incoming.validated_data["lines"]
        ]
        source_class = Numo9BankStatementSource if _is_numo9_bank(request) else ApiStatementSource
        user = request.user if getattr(request.user, "is_authenticated", False) else None
        batch = import_lines(bank, source_class(lines), user=user)
        return Response(
            {
                "import_id": str(batch.public_id),
                "source": batch.source_name,
                "total": batch.lines_total,
                "new": batch.lines_new,
                "duplicate": batch.lines_duplicate,
                "error": batch.lines_error,
            },
            status=201,
        )


def _is_numo9_bank(request: Request) -> bool:
    """The caller is an installation of Numo9 Bank (the W-02 guard cached it on the client)."""
    principal = getattr(request, "auth", None)
    record = getattr(principal, "record", None)
    installation = getattr(record, "_numo9_installation", None)
    return bool(installation is not None and installation.app.key == "bank")
