"""Automatic loan posting API (FN-03-T13), under ``/api/v1/o/<org>/finance/``.

Per loan (``loans/<id>/…``):

- ``GET postings`` — the Postings tab: the loan's posting settings, the organisation's accrual
  setting, the tie-out (ledger vs schedule, FN-03-T12) and the payments **overdue**, **held**
  (with the lock's message), **upcoming** (the next scheduled ones) and **posted** (payments,
  accruals and their reversal, statement interest — each with its journal);
- ``PATCH posting-settings`` — ``posting_mode`` (auto / bank_match / manual),
  ``overdue_grace_days``, ``late_fee_amount``;
- ``POST post-line`` ``{n}`` — "Post now": 201 posted, 200 when it was posted already (the same
  posting, nothing new), 409 ``finance.posting.held`` with the lock's message when it is held;
- ``GET bank-suggestions`` — open bank lines that look like its unposted payments (FN-03-T07);
- ``POST confirm-bank-match`` ``{n, statement_line | bank_transaction, difference,
  variance_account}`` — post the split from a bank line (FN-03-T08): 201, refusals 409;
- ``GET / POST / PATCH statement-match`` — the latest lender statement matched with the schedule
  (``?statement=`` an older one); upload a CSV / XLSX (multipart ``file``) or type the rows in
  (``{rows: [{date, payment, interest, principal, balance}]}``) — 201 with the difference list,
  400 ``finance.lender_statement.*`` when it can't be read; PATCH ``{statement}`` marks it reviewed;
- ``POST statement-interest`` ``{statement_date, amount, period_start?}`` — a line of credit's
  interest from its statement (FN-03-T10): the variance against the calculation is returned.

For the bank screens: ``GET bank-suggestions?statement_line=<id>`` or ``?bank_transaction=<id>``
— the loan payments a bank line may be (the Reconcile panel's suggestion card). And the
organisation's ``GET / PATCH settings`` — ``accrue_loan_interest`` (FN-03-T06).

Features ``finance.loans.read`` / ``.write``; permissions ``finance.loans.view`` (reading) and
``finance.loans.manage`` (posting, confirming, settings, statements). Views carry the queryset of
their model for the tenant sweep.
"""

from __future__ import annotations

import contextlib
import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org, org_context

from .api import READ, WRITE, _one, conflict
from .models import (
    FinanceSettings,
    LenderStatement,
    Loan,
    LoanPosting,
    LoanScheduleLine,
    PostingKind,
    PostingMode,
    PostingSource,
    PostingStatus,
    ScheduleLineStatus,
    StatementSource,
)
from .permissions import LOANS_MANAGE, LOANS_VIEW

UPCOMING = 6


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def _day(params: Any, name: str) -> dt.date | None:
    text = params.get(name)
    if not text:
        return None
    try:
        return dt.date.fromisoformat(str(text))
    except ValueError:
        raise ValidationError({name: [_("Enter a date as YYYY-MM-DD.")]}) from None


def entry_json(entry: Any) -> dict[str, Any] | None:
    if entry is None:
        return None
    from numo9.ledger.sequence import format_journal_number

    return {
        "id": str(entry.public_id),
        "number": entry.number,
        "label": format_journal_number(entry.organisation, entry.number),
        "date": entry.date.isoformat(),
        "status": entry.status,
    }


def posting_json(row: LoanPosting, today: dt.date | None = None) -> dict[str, Any]:
    reversal = None
    if row.kind == PostingKind.ACCRUAL and row.entry is not None:
        reversal = getattr(row.entry, "reversed_by", None)
    body: dict[str, Any] = {
        "id": str(row.public_id),
        "kind": row.kind,
        "status": row.status,
        "source": row.source,
        "n": row.n,
        "version": row.version.version if row.version is not None else None,
        "date": row.date.isoformat(),
        "payment": _money(row.payment),
        "principal": _money(row.principal),
        "interest": _money(row.interest),
        "extra": _money(row.extra),
        "fee": _money(row.fee),
        "variance": _money(row.variance),
        "calculated_interest": _money(row.calculated_interest),
        "period_start": row.period_start.isoformat() if row.period_start else None,
        "period_end": row.period_end.isoformat() if row.period_end else None,
        "reverse_on": row.reverse_on.isoformat() if row.reverse_on else None,
        "hold_code": row.hold_code,
        "hold_message": row.hold_message,
        "entry": entry_json(row.entry),
        "reversal": entry_json(reversal),
        "statement_line": str(row.statement_line.public_id) if row.statement_line else None,
        "bank_transaction": str(row.bank_transaction.public_id) if row.bank_transaction else None,
    }
    if row.status == PostingStatus.OVERDUE and today is not None:
        body["days_overdue"] = (today - row.date).days
    return body


def line_json(line: LoanScheduleLine, today: dt.date) -> dict[str, Any]:
    return {
        "n": line.n,
        "date": line.date.isoformat(),
        "payment": _money(line.payment),
        "interest": _money(line.interest),
        "principal": _money(line.principal),
        "extra": _money(line.extra),
        "closing": _money(line.closing),
        "status": line.status,
        "days_until": (line.date - today).days,
    }


def settings_json(loan: Loan) -> dict[str, Any]:
    return {
        "posting_mode": loan.posting_mode,
        "overdue_grace_days": loan.overdue_grace_days,
        "late_fee_amount": _money(loan.late_fee_amount),
    }


def postings_payload(loan: Loan, today: dt.date) -> dict[str, Any]:
    from .accruals import finance_settings
    from .schedules import NotPeriodic, ensure_schedule
    from .tieout import tie_out

    upcoming: list[dict[str, Any]] = []
    count = 0
    if not loan.is_draft and not loan.is_revolving:
        with contextlib.suppress(NotPeriodic, DjangoValidationError):
            ensure_schedule(loan)
    with org_context(loan.organisation):
        rows = list(
            LoanPosting.objects.filter(loan=loan, deleted_at__isnull=True)
            .select_related("entry", "version", "statement_line", "bank_transaction")
            .order_by("-date", "-pk")
        )
        waiting = {row.n for row in rows if row.kind == PostingKind.PAYMENT}
        lines = LoanScheduleLine.objects.filter(
            organisation=loan.organisation, version__loan=loan, version__active=True
        )
        count = lines.count()
        for line in lines.filter(status=ScheduleLineStatus.SCHEDULED).order_by("n"):
            if line.n in waiting:
                continue
            upcoming.append(line_json(line, today))
            if len(upcoming) >= UPCOMING:
                break
    by_status: dict[str, list[dict[str, Any]]] = {s: [] for s in PostingStatus.values}
    for row in rows:
        by_status[row.status].append(posting_json(row, today))
    by_status[PostingStatus.OVERDUE].sort(key=lambda r: r["date"])
    return {
        "loan": {
            "id": str(loan.public_id),
            "label": loan.label,
            "status": loan.status,
            "direction": loan.direction,
            "is_revolving": loan.is_revolving,
            **settings_json(loan),
        },
        "settings": {
            "accrue_loan_interest": finance_settings(loan.organisation).accrue_loan_interest
        },
        "tieout": tie_out(loan).as_dict() if loan.loan_account_id else None,
        "as_of": today.isoformat(),
        "count": count,
        "overdue": by_status[PostingStatus.OVERDUE],
        "held": by_status[PostingStatus.HELD],
        "upcoming": upcoming,
        "posted": by_status[PostingStatus.POSTED],
    }


AS_OF = OpenApiParameter("as_of", OpenApiTypes.DATE, description="Defaults to today")


class LoanPostingsView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_postings",
        summary="The loan's postings: overdue, held, upcoming and posted, with the tie-out",
        parameters=[AS_OF],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        today = _day(request.query_params, "as_of") or timezone.localdate()
        return Response(postings_payload(loan, today))


class PostingSettingsSerializer(serializers.Serializer[Any]):
    posting_mode = serializers.ChoiceField(choices=PostingMode.choices, required=False)
    overdue_grace_days = serializers.IntegerField(min_value=0, max_value=90, required=False)
    late_fee_amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, min_value=Decimal("0"), allow_null=True, required=False
    )


class LoanPostingSettingsView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_posting_settings",
        summary="How the loan's payments post, when they are overdue and the late fee",
        request=PostingSettingsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        given = PostingSettingsSerializer(data=request.data, partial=True)
        given.is_valid(raise_exception=True)
        with org_context(loan.organisation):
            for name, value in given.validated_data.items():
                setattr(loan, name, value)
            loan.save(update_fields=[*given.validated_data, "updated_at"])
        return Response(settings_json(loan))


class PostLineSerializer(serializers.Serializer[Any]):
    n = serializers.IntegerField(min_value=1)


class LoanPostLineView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_post_line",
        summary="Post a scheduled payment now (once: a posted one answers its posting)",
        request=PostLineSerializer,
        responses={200: OpenApiTypes.OBJECT, 201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .posting import PostingRefused, post_payment
        from .schedules import NotPeriodic, ensure_schedule

        loan = _one(public_id)
        given = PostLineSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        try:
            ensure_schedule(loan)
            result = post_payment(
                loan, given.validated_data["n"], user=request.user, source=PostingSource.MANUAL
            )
        except (PostingRefused, NotPeriodic) as error:
            return conflict(error)
        body = posting_json(result.posting)
        if result.held:
            return Response(
                {
                    "code": "finance.posting.held",
                    "detail": result.posting.hold_message,
                    "posting": body,
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            body, status=status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
        )


class LoanBankSuggestionsView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_bank_suggestions",
        summary="Open bank lines that look like the loan's unposted payments",
        parameters=[AS_OF],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .bank_match import loan_suggestions

        loan = _one(public_id)
        today = _day(request.query_params, "as_of") or timezone.localdate()
        return Response({"results": [s.as_dict() for s in loan_suggestions(loan, today=today)]})


def _bank_line(data: Any) -> Any:
    """The bank line named by ``statement_line`` or ``bank_transaction`` (public ids)."""
    from numo9.banking.models import BankTransaction, StatementLine

    from .bank_match import from_bank_transaction, from_statement_line

    statement_line = data.get("statement_line")
    transaction_id = data.get("bank_transaction")
    if bool(statement_line) == bool(transaction_id):
        raise ValidationError(
            {"statement_line": [_("Name one bank line: a statement line or a bank transaction.")]}
        )
    try:
        if statement_line:
            line = (
                StatementLine.objects.select_related("bank_account", "bank_transaction")
                .filter(public_id=statement_line)
                .first()
            )
            if line is None:
                raise NotFound
            return from_statement_line(line)
        txn = (
            BankTransaction.objects.select_related("bank_account", "contact")
            .filter(public_id=transaction_id)
            .first()
        )
    except DjangoValidationError:
        raise NotFound from None
    if txn is None:
        raise NotFound
    return from_bank_transaction(txn)


class BankLineSuggestionsView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_bank_line_loan_suggestions",
        summary="The loan payments a bank line may be (suggestion card of the Reconcile screen)",
        parameters=[
            OpenApiParameter("statement_line", OpenApiTypes.UUID),
            OpenApiParameter("bank_transaction", OpenApiTypes.UUID),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .bank_match import suggest

        bank_line = _bank_line(request.query_params)
        return Response({"results": [s.as_dict() for s in suggest(bank_line)]})


class ConfirmSerializer(serializers.Serializer[Any]):
    n = serializers.IntegerField(min_value=1)
    statement_line = serializers.UUIDField(required=False)
    bank_transaction = serializers.UUIDField(required=False)
    difference = serializers.ChoiceField(
        choices=("extra", "fee", "variance"), required=False, allow_null=True
    )
    variance_account = serializers.UUIDField(required=False, allow_null=True)


class LoanConfirmBankMatchView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_confirm_bank_match",
        summary="Post a payment from a bank line: the split instead of a single expense line",
        request=ConfirmSerializer,
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.ledger.models import Account

        from .bank_confirm import confirm_bank_match
        from .posting import PostingRefused

        loan = _one(public_id)
        given = ConfirmSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        data = given.validated_data
        bank_line = _bank_line(
            {
                "statement_line": data.get("statement_line"),
                "bank_transaction": data.get("bank_transaction"),
            }
        )
        account = None
        if data.get("variance_account"):
            account = Account.objects.filter(public_id=data["variance_account"]).first()
            if account is None:
                raise ValidationError(
                    {"variance_account": [_("Choose an account of this organisation.")]}
                )
        try:
            done = confirm_bank_match(
                loan,
                data["n"],
                bank_line,
                difference=data.get("difference"),
                variance_account=account,
                user=request.user,
            )
        except (PostingRefused, DjangoValidationError) as error:
            return conflict(error)
        body = {
            "posting": posting_json(done.result.posting),
            "difference": _money(done.difference),
            "choice": done.choice,
            "version": done.version,
        }
        if done.result.held:
            return Response(
                {
                    "code": "finance.posting.held",
                    "detail": done.result.posting.hold_message,
                    **body,
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(body, status=status.HTTP_201_CREATED)


def statement_json(statement: LenderStatement) -> dict[str, Any]:
    return {
        "id": str(statement.public_id),
        "source": statement.source,
        "file_name": statement.file_name,
        "statement_date": statement.statement_date.isoformat(),
        "created_at": statement.created_at.isoformat() if statement.created_at else None,
        "reviewed_at": statement.reviewed_at.isoformat() if statement.reviewed_at else None,
    }


def _statement(loan: Loan, public_id: Any) -> LenderStatement:
    with org_context(loan.organisation):
        query = LenderStatement.objects.filter(loan=loan, deleted_at__isnull=True)
        try:
            found = (
                query.filter(public_id=public_id).first()
                if public_id
                else query.order_by("-created_at", "-pk").first()
            )
        except DjangoValidationError:
            found = None
    if found is None:
        raise NotFound
    statement: LenderStatement = found
    return statement


class LoanStatementMatchView(APIView):
    queryset = Loan._base_manager.none()
    parser_classes = (JSONParser, MultiPartParser, FormParser)

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_statement_match",
        summary="The latest lender statement (or ?statement=) matched with the schedule",
        parameters=[OpenApiParameter("statement", OpenApiTypes.UUID)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .lender_statements import match_statement

        loan = _one(public_id)
        try:
            statement = _statement(loan, request.query_params.get("statement"))
        except NotFound:
            if request.query_params.get("statement"):
                raise
            return Response({"statement": None, "match": None})
        return Response(
            {"statement": statement_json(statement), "match": match_statement(statement).as_dict()}
        )

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_statement_match_create",
        summary="Import a lender statement (CSV / XLSX file, or rows typed in) and match it",
        request=OpenApiTypes.OBJECT,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .lender_statements import (
            LenderStatementInvalid,
            manual_rows,
            match_statement,
            read_rows,
            record_statement,
        )

        loan = _one(public_id)
        upload = request.FILES.get("file")
        try:
            if upload is not None:
                name = upload.name or "statement.csv"
                rows = read_rows(upload.read(), name)
                source = (
                    StatementSource.XLSX if name.lower().endswith(".xlsx") else StatementSource.CSV
                )
            else:
                items = dict(request.data).get("rows") if hasattr(request.data, "keys") else None
                if not isinstance(items, list):
                    raise ValidationError(
                        {"rows": [_("Upload a file or type the statement's rows in.")]}
                    )
                rows, name, source = manual_rows(items), "", StatementSource.MANUAL
        except LenderStatementInvalid as error:
            return Response(
                {"code": error.code, "detail": error.messages[0]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        statement = record_statement(loan, rows, source=source, file_name=name, user=request.user)
        return Response(
            {"statement": statement_json(statement), "match": match_statement(statement).as_dict()},
            status=status.HTTP_201_CREATED,
        )

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_statement_match_review",
        summary="Mark a lender statement reviewed",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        payload: Any = request.data
        statement = _statement(loan, payload.get("statement") if hasattr(payload, "get") else None)
        with org_context(loan.organisation):
            statement.reviewed_at = timezone.now()
            statement.reviewed_by = request.user if request.user.is_authenticated else None
            statement.save(update_fields=["reviewed_at", "reviewed_by", "updated_at"])
        return Response(statement_json(statement))


class StatementInterestSerializer(serializers.Serializer[Any]):
    statement_date = serializers.DateField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    period_start = serializers.DateField(required=False, allow_null=True)


class LoanStatementInterestView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_statement_interest",
        summary="Post a line of credit's interest from its statement (variance vs calculated)",
        request=StatementInterestSerializer,
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .posting import PostingRefused
        from .statement_interest import post_statement_interest

        loan = _one(public_id)
        given = StatementInterestSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        data = given.validated_data
        try:
            result = post_statement_interest(
                loan,
                data["statement_date"],
                data["amount"],
                period_start=data.get("period_start"),
                user=request.user,
            )
        except PostingRefused as error:
            return conflict(error)
        body = posting_json(result.posting)
        if result.held:
            return Response(
                {
                    "code": "finance.posting.held",
                    "detail": result.posting.hold_message,
                    "posting": body,
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            body, status=status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
        )


class FinanceSettingsSerializer(serializers.Serializer[Any]):
    accrue_loan_interest = serializers.BooleanField()


class FinanceSettingsView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_settings",
        summary="The organisation's Finance settings (month-end loan interest accrual)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .accruals import finance_settings

        found = finance_settings(current_org())
        return Response({"accrue_loan_interest": found.accrue_loan_interest})

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_settings_update",
        summary="Turn the month-end loan interest accrual on or off",
        request=FinanceSettingsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any) -> Response:
        from .accruals import finance_settings

        given = FinanceSettingsSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        organisation = current_org()
        found = finance_settings(organisation)
        with org_context(organisation):
            found.accrue_loan_interest = given.validated_data["accrue_loan_interest"]
            found.save(update_fields=["accrue_loan_interest", "updated_at"])
        return Response({"accrue_loan_interest": found.accrue_loan_interest})
