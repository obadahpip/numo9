"""Reconciliation API (F-05-T11), under ``/api/v1/o/<org>/bank-accounts/<id>/reconcile/``.

Reads (permission ``accounting.banking.view``, feature ``accounting.banking.read``):

- ``GET settings`` → ``{enabled, opening_balance, opening_date, date_window}``;
- ``GET lines`` ``?state=unreconciled|reconciled|all`` (default unreconciled) ``&from=&to=&q=
  &limit=&offset=`` → ``{results: [statement line + match id], counts: {reconciled,
  unreconciled, total}}`` — the left pane and its progress bar (ignored lines left out);
- ``GET suggestions?line=<id>&window=&limit=`` → ``{line, suggestions: [...]}``; without ``line``,
  ``{results: [{line, suggestions}]}`` for the first ``lines`` (default 20, ≤ 100) unreconciled
  lines, oldest first. A suggestion: ``{kind: ledger|invoice, score, reasons, amount, date,
  days_apart, ledger_line?: {ref, journal, line, date, amount, kind, source, contact,
  description}, invoice?: {id, number, contact, due_date, open_balance}}``;
- ``GET find?q=&amount=&from=&to=&kinds=invoice,bill,ledger&limit=`` → ``{invoices, bills,
  ledger_lines}``;
- ``GET report?as_of=`` → the reconciliation report (``report.ReconciliationReport.as_dict``);
- ``GET report/export?file=pdf|xlsx|csv&as_of=`` → the same report as a file, rendered by the
  K-01 report exports from the screen's rows (``export.report_body``, F-05-T14).

Writes (permission ``accounting.banking.reconcile``, feature ``accounting.banking.write``;
settings: ``accounting.banking.manage``):

- ``PATCH settings`` ``{enabled?, opening_balance?, opening_date?, date_window?}``;
- ``POST match`` ``{statement_lines: [id], ledger_lines: ["<journal id>:<line no>"],
  invoices: [{invoice: id, amount}], bills: [{bill: id, amount}]}`` → 201 match — with invoices
  or bills it is Find & match (the payments are created);
- ``POST split`` ``{statement_line, ledger_lines, invoices, bills, remainder: {account,
  description, tax_code, contact, taxes: [{role, amount, recoverable}]}}`` → 201 ``{match,
  transaction}``;
- ``POST create-from-line`` ``{statement_line, rule? | transfer_account? | coding?: {lines:
  [{account, amount, description, tax_code, taxes}], contact, reference, tax_mode}}`` (none of
  them: the line's existing coding) → 201 ``{match, transaction, transfer}``;
- ``POST unreconcile`` ``{match | statement_line, reason}`` → 200 match (``reversed_at`` set).
  Dated in a locked Bank period it also needs ``accounting.banking.unlock``.

A match: ``{id, kind, source, total, date, matched_by, matched_at, reversed_at, reason,
statement_lines: [...], ledger_lines: [{ref, journal: {id, number}, line, amount}]}``.

Refusals: ``{code, detail, ...params}`` with the status of ``errors.ReconcileError`` (400 input,
403 locked period, 409 disabled / already matched, 422 difference with ``difference``); posting
refusals as the other banking APIs (400 ``{code, detail}``, the cash guard 409/422, lock dates
409 ``lock.violation``).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.ledger.journals_api import _refused as journal_refused
from numo9.ledger.models import Account, LedgerError
from numo9.ledger.policy import JournalRuleError
from numo9.orgsettings.locks import acting_user
from numo9.rbac.drf import requires_permission
from numo9.reports.exports import FORMATS

from ..api import READ, WRITE, _bank
from ..models import (
    BankAccount,
    BankRule,
    ReconciliationMatch,
    ReconciliationStatementItem,
    StatementLine,
    StatementLineStatus,
)
from ..permissions import BANKING_MANAGE, BANKING_RECONCILE, BANKING_VIEW
from ..transactions import MoneyLine, TaxPortion
from .create import Coding, create_from_line
from .errors import ReconcileError
from .export import export_reconciliation
from .find import KINDS, find_and_match, find_candidates
from .matching import match, unreconcile, unreconcile_line
from .report import reconciliation_report, statement_line_row
from .settings import UNSET, reconciliation_settings, update_reconciliation_settings
from .split import Remainder, split_line
from .suggestions import suggest


def refused(error: DjangoValidationError) -> Response:
    """A refusal as ``{code, detail, ...params}`` (module docstring)."""
    if isinstance(error, JournalRuleError):
        return journal_refused(error)
    code = getattr(error, "code", None) or "invalid"
    body: dict[str, Any] = {"code": code, "detail": " ".join(str(m) for m in error.messages)}
    if isinstance(error, ReconcileError):
        body.update(error.data)
        return Response(body, status=error.status)
    return Response(body, status=status.HTTP_400_BAD_REQUEST)


def _guarded(action: Any) -> Response:
    try:
        result: Response = action()
    except (ReconcileError, JournalRuleError, LedgerError, DjangoValidationError) as error:
        return refused(error)
    return result


def match_row(found: ReconciliationMatch) -> dict[str, Any]:
    items = found.ledger_items.select_related("entry").order_by("pk")
    lines = StatementLine._base_manager.filter(reconciliation_items__match=found).order_by(
        "date", "pk"
    )
    person = found.matched_by
    return {
        "id": str(found.public_id),
        "kind": found.kind,
        "source": found.source,
        "total": f"{found.total:.2f}",
        "date": found.date.isoformat(),
        "matched_by": {"id": str(person.public_id), "name": person.name} if person else None,
        "matched_at": found.matched_at,
        "reversed_at": found.reversed_at,
        "reason": found.reason,
        "statement_lines": [statement_line_row(line) for line in lines],
        "ledger_lines": [
            {
                "ref": f"{item.entry.public_id}:{item.line_no}",
                "journal": {"id": str(item.entry.public_id), "number": item.entry.number},
                "line": item.line_no,
                "amount": f"{item.amount:.2f}",
            }
            for item in items
        ],
    }


def _date(value: str | None, name: str) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise serializers.ValidationError({name: [_("Use a date as YYYY-MM-DD.")]}) from None


def _int(value: str | None, name: str, default: int, top: int) -> int:
    if value in (None, ""):
        return default
    try:
        number = int(str(value))
    except ValueError:
        raise serializers.ValidationError({name: [_("Use a whole number.")]}) from None
    return min(max(number, 0), top)


def _lines(
    bank: BankAccount, ids: list[Any], field: str = "statement_lines"
) -> list[StatementLine]:
    found = {
        line.public_id: line
        for line in StatementLine.objects.select_related("bank_account").filter(
            bank_account=bank, public_id__in=ids
        )
    }
    missing = [str(pk) for pk in ids if pk not in found]
    if missing:
        raise serializers.ValidationError(
            {field: [_("These statement lines aren't on this account: %s") % ", ".join(missing)]}
        )
    return [found[pk] for pk in ids]


def _account(public_id: Any, field: str) -> Account:
    found: Account | None = Account.objects.filter(public_id=public_id).first()
    if found is None:
        raise serializers.ValidationError({field: [_("That account doesn't exist.")]})
    return found


def _contact(public_id: Any) -> Any:
    if not public_id:
        return None
    from numo9.contacts.models import Contact

    found = Contact.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    if found is None:
        raise serializers.ValidationError({"contact": [_("That contact doesn't exist.")]})
    return found


# ---- serializers --------------------------------------------------------------------------------


class SettingsInputSerializer(serializers.Serializer[Any]):
    enabled = serializers.BooleanField(required=False)
    opening_balance = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    opening_date = serializers.DateField(required=False, allow_null=True)
    date_window = serializers.IntegerField(required=False, min_value=0, max_value=60)


class TaxPortionSerializer(serializers.Serializer[Any]):
    role = serializers.CharField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    recoverable = serializers.BooleanField(required=False, default=True)


class TargetSerializer(serializers.Serializer[Any]):
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)


class InvoiceTargetSerializer(TargetSerializer):
    invoice = serializers.UUIDField()


class BillTargetSerializer(TargetSerializer):
    bill = serializers.UUIDField()


class TargetsSerializer(serializers.Serializer[Any]):
    ledger_lines = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    invoices = InvoiceTargetSerializer(many=True, required=False, default=list)
    bills = BillTargetSerializer(many=True, required=False, default=list)


class MatchInputSerializer(TargetsSerializer):
    statement_lines = serializers.ListField(child=serializers.UUIDField(), min_length=1)


class RemainderSerializer(serializers.Serializer[Any]):
    account = serializers.UUIDField()
    description = serializers.CharField(required=False, allow_blank=True, default="")
    tax_code = serializers.CharField(required=False, allow_blank=True, default="")
    contact = serializers.UUIDField(required=False, allow_null=True, default=None)
    taxes = TaxPortionSerializer(many=True, required=False, default=list)


class SplitInputSerializer(TargetsSerializer):
    statement_line = serializers.UUIDField()
    remainder = RemainderSerializer()


class CodingLineSerializer(serializers.Serializer[Any]):
    account = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    tax_code = serializers.CharField(required=False, allow_blank=True, default="")
    taxes = TaxPortionSerializer(many=True, required=False, default=list)


class CodingSerializer(serializers.Serializer[Any]):
    lines = CodingLineSerializer(many=True, min_length=1)  # type: ignore[call-arg]
    contact = serializers.UUIDField(required=False, allow_null=True, default=None)
    reference = serializers.CharField(required=False, allow_blank=True, default="")
    tax_mode = serializers.ChoiceField(
        choices=["exclusive", "inclusive", "no_tax"], required=False, default="inclusive"
    )


class CreateInputSerializer(serializers.Serializer[Any]):
    statement_line = serializers.UUIDField()
    rule = serializers.UUIDField(required=False, allow_null=True, default=None)
    transfer_account = serializers.UUIDField(required=False, allow_null=True, default=None)
    coding = CodingSerializer(required=False, allow_null=True, default=None)


class UnreconcileInputSerializer(serializers.Serializer[Any]):
    match = serializers.UUIDField(required=False, allow_null=True, default=None)
    statement_line = serializers.UUIDField(required=False, allow_null=True, default=None)
    reason = serializers.CharField(allow_blank=True)


def _taxes(rows: list[dict[str, Any]]) -> tuple[TaxPortion, ...]:
    return tuple(TaxPortion(r["role"], r["amount"], r.get("recoverable", True)) for r in rows)


def _targets(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "ledger_refs": list(data.get("ledger_lines") or []),
        "invoices": [(row["invoice"], row["amount"]) for row in data.get("invoices") or []],
        "bills": [(row["bill"], row["amount"]) for row in data.get("bills") or []],
    }


# ---- views --------------------------------------------------------------------------------------


class ReconcileSettingsView(APIView):
    queryset = BankAccount._base_manager.none()

    @requires_permission(BANKING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="bank_reconcile_settings_read", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(reconciliation_settings(_bank(public_id)).as_dict())

    @requires_permission(BANKING_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="bank_reconcile_settings_update",
        request=SettingsInputSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        bank = _bank(public_id)  # 404 for another organisation's account, before the input
        payload = SettingsInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        return _guarded(
            lambda: Response(
                update_reconciliation_settings(
                    bank,
                    enabled=data.get("enabled", UNSET),
                    opening_balance=data.get("opening_balance", UNSET),
                    opening_date=data.get("opening_date", UNSET),
                    date_window=data.get("date_window", UNSET),
                ).as_dict()
            )
        )


class ReconcileLinesView(APIView):
    queryset = BankAccount._base_manager.none()

    @requires_permission(BANKING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="bank_reconcile_lines", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        bank = _bank(public_id)
        params = request.query_params
        lines = StatementLine.objects.filter(bank_account=bank).exclude(
            status=StatementLineStatus.IGNORED
        )
        start, end = _date(params.get("from"), "from"), _date(params.get("to"), "to")
        if start:
            lines = lines.filter(date__gte=start)
        if end:
            lines = lines.filter(date__lte=end)
        if params.get("q"):
            q = params["q"]
            lines = lines.filter(
                Q(description__icontains=q) | Q(payee__icontains=q) | Q(reference__icontains=q)
            )
        done = lines.filter(reconciled=True).count()
        total = lines.count()
        state = params.get("state", "unreconciled")
        if state == "unreconciled":
            lines = lines.filter(reconciled=False)
        elif state == "reconciled":
            lines = lines.filter(reconciled=True)
        limit = _int(params.get("limit"), "limit", 100, 500) or 100
        offset = _int(params.get("offset"), "offset", 0, 10**9)
        page = list(lines.order_by("date", "pk")[offset : offset + limit])
        matches = dict(
            ReconciliationStatementItem.objects.filter(
                statement_line_id__in=[line.pk for line in page], active=True
            ).values_list("statement_line_id", "match__public_id")
        )
        results = []
        for line in page:
            row = statement_line_row(line)
            row["match"] = str(matches[line.pk]) if line.pk in matches else None
            results.append(row)
        return Response(
            {
                "results": results,
                "counts": {"reconciled": done, "unreconciled": total - done, "total": total},
            }
        )


class ReconcileSuggestionsView(APIView):
    queryset = BankAccount._base_manager.none()

    @requires_permission(BANKING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="bank_reconcile_suggestions", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        bank = _bank(public_id)
        params = request.query_params
        window = params.get("window")
        days = _int(window, "window", bank.reconciliation_date_window, 60)
        limit = _int(params.get("limit"), "limit", 3, 10) or 3

        def one(line: StatementLine) -> dict[str, Any]:
            return {
                "line": statement_line_row(line),
                "suggestions": [s.as_dict() for s in suggest(line, window=days, limit=limit)],
            }

        if params.get("line"):
            (line,) = _lines(bank, [_uuid(params["line"], "line")], "line")
            return Response(one(line))
        count = _int(params.get("lines"), "lines", 20, 100) or 20
        pending = StatementLine.objects.filter(bank_account=bank, reconciled=False).exclude(
            status=StatementLineStatus.IGNORED
        )
        return Response({"results": [one(line) for line in pending.order_by("date", "pk")[:count]]})


def _uuid(value: str, name: str) -> Any:
    import uuid

    try:
        return uuid.UUID(value)
    except ValueError:
        raise serializers.ValidationError({name: [_("Not a valid ID.")]}) from None


class ReconcileFindView(APIView):
    queryset = BankAccount._base_manager.none()

    @requires_permission(BANKING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="bank_reconcile_find", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        bank = _bank(public_id)
        params = request.query_params
        amount = None
        if params.get("amount"):
            try:
                amount = Decimal(params["amount"]).quantize(Decimal("0.01"))
            except ArithmeticError:
                raise serializers.ValidationError({"amount": [_("Not an amount.")]}) from None
        kinds = [k for k in (params.get("kinds") or ",".join(KINDS)).split(",") if k in KINDS]
        found = find_candidates(
            bank,
            q=params.get("q", ""),
            amount=amount,
            date_from=_date(params.get("from"), "from"),
            date_to=_date(params.get("to"), "to"),
            kinds=kinds,
            limit=_int(params.get("limit"), "limit", 50, 200) or 50,
        )
        return Response(found.as_dict())


class ReconcileMatchView(APIView):
    queryset = BankAccount._base_manager.none()

    @requires_permission(BANKING_RECONCILE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="bank_reconcile_match",
        request=MatchInputSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        bank = _bank(public_id)  # 404 for another organisation's account, before the input
        payload = MatchInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        lines = _lines(bank, list(data["statement_lines"]))
        targets = _targets(data)

        def run() -> Response:
            if targets["invoices"] or targets["bills"]:
                made = find_and_match(lines, **targets, user=acting_user())
            else:
                made = match(lines, targets["ledger_refs"], user=acting_user())
            return Response(match_row(made), status=status.HTTP_201_CREATED)

        return _guarded(run)


class ReconcileSplitView(APIView):
    queryset = BankAccount._base_manager.none()

    @requires_permission(BANKING_RECONCILE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="bank_reconcile_split",
        request=SplitInputSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        bank = _bank(public_id)  # 404 for another organisation's account, before the input
        payload = SplitInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        (line,) = _lines(bank, [data["statement_line"]], "statement_line")
        rest = data["remainder"]
        remainder = Remainder(
            _account(rest["account"], "remainder"),
            description=rest.get("description", ""),
            tax_code=rest.get("tax_code", ""),
            taxes=_taxes(rest.get("taxes") or []),
            contact=_contact(rest.get("contact")),
        )

        def run() -> Response:
            result = split_line(line, remainder=remainder, **_targets(data), user=acting_user())
            return Response(
                {
                    "match": match_row(result.match),
                    "transaction": {
                        "id": str(result.transaction.public_id),
                        "kind": result.transaction.kind,
                        "total": f"{result.transaction.total:.2f}",
                    },
                },
                status=status.HTTP_201_CREATED,
            )

        return _guarded(run)


class ReconcileCreateView(APIView):
    queryset = BankAccount._base_manager.none()

    @requires_permission(BANKING_RECONCILE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="bank_reconcile_create_from_line",
        request=CreateInputSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        bank = _bank(public_id)  # 404 for another organisation's account, before the input
        payload = CreateInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        (line,) = _lines(bank, [data["statement_line"]], "statement_line")
        rule = None
        if data.get("rule"):
            rule = BankRule.objects.filter(public_id=data["rule"], deleted_at__isnull=True).first()
            if rule is None:
                raise serializers.ValidationError({"rule": [_("That rule doesn't exist.")]})
        other = None
        if data.get("transfer_account"):
            other = (
                BankAccount.objects.select_related("gl_account")
                .filter(public_id=data["transfer_account"], deleted_at__isnull=True)
                .first()
            )
            if other is None:
                raise serializers.ValidationError(
                    {"transfer_account": [_("That bank account doesn't exist.")]}
                )
        coding = None
        if data.get("coding"):
            given = data["coding"]
            coding = Coding(
                lines=[
                    MoneyLine(
                        _account(row["account"], "coding"),
                        row["amount"],
                        description=row.get("description", ""),
                        tax_code=row.get("tax_code", ""),
                        taxes=_taxes(row.get("taxes") or []),
                    )
                    for row in given["lines"]
                ],
                contact=_contact(given.get("contact")),
                reference=given.get("reference", ""),
                tax_mode=given.get("tax_mode", "inclusive"),
            )

        def run() -> Response:
            result = create_from_line(
                line, rule=rule, coding=coding, transfer_account=other, user=acting_user()
            )
            txn, moved = result.transaction, result.transfer
            return Response(
                {
                    "match": match_row(result.match),
                    "transaction": {
                        "id": str(txn.public_id),
                        "kind": txn.kind,
                        "total": f"{txn.total:.2f}",
                    }
                    if txn
                    else None,
                    "transfer": {"id": str(moved.public_id), "amount": f"{moved.amount:.2f}"}
                    if moved
                    else None,
                },
                status=status.HTTP_201_CREATED,
            )

        return _guarded(run)


class ReconcileUnreconcileView(APIView):
    queryset = BankAccount._base_manager.none()

    @requires_permission(BANKING_RECONCILE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="bank_reconcile_unreconcile",
        request=UnreconcileInputSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        bank = _bank(public_id)  # 404 for another organisation's account, before the input
        payload = UnreconcileInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        reason = data.get("reason", "")

        def run() -> Response:
            if data.get("match"):
                found = ReconciliationMatch.objects.filter(
                    public_id=data["match"], bank_account=bank
                ).first()
                if found is None:
                    raise NotFound(_("That match doesn't exist."))
                made = unreconcile(found, reason=reason, user=acting_user())
            elif data.get("statement_line"):
                (line,) = _lines(bank, [data["statement_line"]], "statement_line")
                made = unreconcile_line(line, reason=reason, user=acting_user())
            else:
                raise serializers.ValidationError(
                    {"match": [_("Give the match or the statement line to unreconcile.")]}
                )
            return Response(match_row(made))

        return _guarded(run)


class ReconcileReportView(APIView):
    queryset = BankAccount._base_manager.none()

    @requires_permission(BANKING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="bank_reconcile_report", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        bank = _bank(public_id)
        as_of = _date(request.query_params.get("as_of"), "as_of")
        return Response(reconciliation_report(bank, as_of).as_dict())


class ReconcileReportExportView(APIView):
    """``GET report/export?file=pdf|xlsx|csv&as_of=`` (F-05-T14): the report as a file — the
    screen's rows, labels and amounts (``export.report_body``) through the K-01 renderers."""

    queryset = BankAccount._base_manager.none()

    @requires_permission(BANKING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="bank_reconcile_report_export",
        summary="The reconciliation report as PDF, XLSX or CSV — the same figures as the screen",
        parameters=[
            OpenApiParameter("file", str, required=True, enum=list(FORMATS)),
            OpenApiParameter("as_of", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response | HttpResponse:
        bank = _bank(public_id)
        params = request.query_params
        fmt = params.get("file") or ""
        if fmt not in FORMATS:
            raise serializers.ValidationError(
                {"file": [_("Choose one of: %s.") % ", ".join(FORMATS)]}
            )
        as_of = _date(params.get("as_of"), "as_of")
        report = reconciliation_report(bank, as_of).as_dict()
        name, content_type, content = export_reconciliation(
            report, bank.organisation, fmt, today=timezone.localdate()
        )
        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response
