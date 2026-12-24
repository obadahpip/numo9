"""Loans API (FN-01-T11), under ``/api/v1/o/<org>/finance/``.

- ``GET finance/loans`` — the register: filters ``status`` (comma list), ``type``, ``direction``,
  ``archived`` (``false`` default, ``true``, ``all``), ``q`` (lender or borrower, reference, name,
  type), ``ordering`` (``created_at``, ``reference``, ``principal``, ``nominal_annual_rate``, with
  ``-``); pages of ``limit`` (1–200, 50) from ``offset``. Each row carries the balance
  (``balances.outstanding``), the next payment date, the rate and the status; ``status_counts``
  for the chips.
- ``POST finance/loans`` — add a **draft** loan. ``provision_accounts: true`` also creates and
  links its accounts (FN-01-T06) in the same transaction.
- ``POST finance/loans/account-preview`` — the accounts an unsaved loan (type, direction,
  contact, reference, name, chosen accounts) would use or create; nothing is saved.
- ``GET`` / ``PATCH`` / ``DELETE finance/loans/<id>`` — every field; terms change only in draft
  (409 ``finance.loan.terms_locked``); delete only a draft with nothing posted.
- ``GET`` / ``POST finance/loans/<id>/accounts`` — the account preview of the loan / confirm it.
- ``POST finance/loans/<id>/activate`` — draft → active (FN-01-T10 guards); with
  ``disburse: true`` the disbursement is posted in the same transaction.
- ``POST finance/loans/<id>/status`` — ``{status: paid_off | refinanced | written_off, reason}``.
- ``POST finance/loans/<id>/archive`` / ``…/restore``.
- ``POST finance/loans/<id>/disbursement`` — post it (``account``, ``date``, ``not_duplicate``)
  or link ``entry`` (FN-01-T07).
- ``POST finance/loans/<id>/opening-balance`` — existing-loan onboarding (FN-01-T08).
- ``GET`` / ``POST finance/loans/<id>/documents`` and ``DELETE …/documents/<attachment id>`` —
  the contract and other documents (A-06 attachments, FN-01-T12);
- ``financed_asset`` — the I-01 asset the loan financed: a nullable placeholder refused until
  Fixed assets is installed (``numo9.finance.assets``);
- ``GET`` / ``POST finance/loans/<id>/events`` — the loan's timeline (disbursement, opening
  balance, draws, repayments, rate changes, fees, status changes) / record a ``draw``,
  ``repayment`` (FN-01-T09), ``rate_change`` or ``fee`` (FN-01-T04).

Rule refusals keep DRF's ``{field: [messages]}`` shape with the rule codes (400); refusals of
the loan's state (already disbursed, illegal transition, terms locked, over the limit…) answer
**409** ``{code, detail}``.

Features ``finance.loans.read`` / ``.write`` (the Finance product — 402 without it);
permissions ``finance.loans.view`` / ``.manage``. Tenant sweep factories ``finance.Loan``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import status as loan_status
from .assets import asset_summary, assets_available, resolve_asset
from .balances import outstanding
from .disbursement import DisbursementRefused, disburse, link_disbursement
from .models import (
    TRANSITIONS,
    Compounding,
    FeeTreatment,
    Loan,
    LoanDirection,
    LoanEventKind,
    LoanFee,
    LoanRateChange,
    LoanStatus,
    LoanType,
    PaymentFrequency,
    PaymentType,
    RateChangeBasis,
    RateType,
)
from .onboarding import onboard_existing
from .permissions import LOANS_MANAGE, LOANS_VIEW
from .provisioning import LoanAccountProvisioner, as_dicts
from .revolving import record_draw, record_repayment
from .schedules import RecalculationRefused
from .status import StatusRefused

READ = "finance.loans.read"
WRITE = "finance.loans.write"
MAX_LIMIT, DEFAULT_LIMIT = 200, 50
ORDERINGS = ("created_at", "reference", "principal", "nominal_annual_rate")

TERM_INPUTS = (
    "type",
    "direction",
    "reference",
    "name",
    "currency",
    "principal",
    "nominal_annual_rate",
    "rate_type",
    "compounding",
    "payment_frequency",
    "term_months",
    "amortisation_months",
    "payment_type",
    "payment_amount",
    "balloon_amount",
    "disbursement_date",
    "first_payment_date",
    "roll_to_business_day",
    "rate_change_basis",
    "security_note",
    "is_revolving",
    "daily_balance_basis",
)
ACCOUNT_INPUTS = ("loan_account", "interest_account", "accrued_interest_account", "bank_account")


# ---- rate parsing (forgiving input, §3.1 rule 7) -------------------------------------------------


def parse_rate(value: Any) -> Decimal:
    """``6.99``, ``"6.99"``, ``"6.99%"`` and ``"0.0699"`` are all 6.99 %: a value below 1 without a
    percent sign is read as a fraction (0.0699 → 6.99)."""
    text = str(value).strip().replace(",", ".").replace(" ", "")
    percent = text.endswith("%")
    try:
        number = Decimal(text.rstrip("%"))
    except InvalidOperation:
        raise ValueError(text) from None
    if not percent and 0 < number < 1:
        number *= 100
    return number.quantize(Decimal("0.0001"))


@extend_schema_field(OpenApiTypes.STR)
class RateField(serializers.Field[Decimal, Any, Any, Any]):
    def to_internal_value(self, data: Any) -> Decimal:
        try:
            return parse_rate(data)
        except ValueError:
            raise serializers.ValidationError(
                _("Enter the rate as a number, for example 6.99, 6.99% or 0.0699.")
            ) from None

    def to_representation(self, value: Decimal) -> str:
        return f"{value:.4f}"


# ---- output --------------------------------------------------------------------------------------


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def _account(account: Any) -> dict[str, Any] | None:
    if account is None:
        return None
    return {"id": str(account.public_id), "code": account.code, "name": account.name}


def _contact(contact: Any) -> dict[str, Any] | None:
    if contact is None:
        return None
    return {"id": str(contact.public_id), "name": contact.display_name}


def _entry(entry: Any) -> dict[str, Any] | None:
    if entry is None:
        return None
    return {
        "id": str(entry.public_id),
        "number": entry.number,
        "date": entry.date,
        "status": entry.status,
    }


def next_payment(loan: Loan, today: dt.date | None = None) -> dt.date | None:
    """The next payment date the register knows before FN-02's schedule: the existing loan's
    next payment, else the first payment while it is still ahead. None when closed."""
    if loan.status in (LoanStatus.PAID_OFF, LoanStatus.REFINANCED, LoanStatus.WRITTEN_OFF):
        return None
    today = today or timezone.localdate()
    for candidate in (loan.next_payment_date, loan.first_payment_date):
        if candidate is not None and candidate >= today:
            return candidate
    start = loan.next_payment_date or loan.first_payment_date
    if start is None:
        return None
    # Both dates are behind: the first scheduled date on or after today (as the Schedule tab).
    from numo9.finance.schedule.dates import MAX_PAYMENTS, payment_dates

    try:
        dates = payment_dates(start, loan.payment_frequency, MAX_PAYMENTS)
    except ValueError:
        return start
    return next((d.date for d in dates if d.date >= today), start)


def summary(loan: Loan) -> dict[str, Any]:
    return {
        "id": str(loan.public_id),
        "label": loan.label,
        "name": loan.name,
        "type": loan.type,
        "direction": loan.direction,
        "contact": _contact(loan.contact),
        "reference": loan.reference,
        "currency": loan.currency,
        "principal": _money(loan.principal),
        "nominal_annual_rate": f"{loan.nominal_annual_rate:.4f}",
        "rate_type": loan.rate_type,
        "payment_frequency": loan.payment_frequency,
        "term_months": loan.term_months,
        "balance": _money(outstanding(loan)),
        "next_payment_date": next_payment(loan),
        "status": loan.status,
        "is_revolving": loan.is_revolving,
        "is_existing": loan.is_existing,
        "archived": loan.archived_at is not None,
        "updated_at": loan.updated_at,
    }


def detail(loan: Loan) -> dict[str, Any]:
    body = summary(loan)
    for field in TERM_INPUTS:
        value = getattr(loan, field)
        if isinstance(value, Decimal):
            value = f"{value:.4f}" if field == "nominal_annual_rate" else _money(value)
        body[field] = value
    for field in ACCOUNT_INPUTS:
        body[field] = _account(getattr(loan, field))
    body.update(
        {
            "is_shareholder_loan": loan.is_shareholder_loan,
            "number_of_payments": loan.number_of_payments,
            "terms_locked": not loan.is_draft,
            "allowed_statuses": sorted(TRANSITIONS[loan.status]),
            "status_reason": loan.status_reason,
            "status_changed_at": loan.status_changed_at,
            "disbursement": {
                "entry": _entry(loan.disbursement_entry),
                "linked": loan.disbursement_linked,
                "account": _account(loan.disbursement_account),
            },
            "opening": {
                "balance": _money(loan.opening_balance),
                "as_of": loan.opening_balance_date,
                "next_payment_date": loan.next_payment_date,
                "remaining_payments": loan.remaining_payments,
                "source": loan.opening_source,
                "entry": _entry(loan.opening_entry),
            },
            "fees": [
                {
                    "id": str(f.public_id),
                    "description": f.description,
                    "amount": _money(f.amount),
                    "treatment": f.treatment,
                    "date": f.date,
                }
                for f in loan.fees.filter(deleted_at__isnull=True)
            ],
            "financed_asset": asset_summary(loan.financed_asset_ref),
            "assets_available": assets_available(),
            "documents_count": len(documents_of(loan)),
            "archived_at": loan.archived_at,
            "created_at": loan.created_at,
        }
    )
    return body


def _queryset() -> QuerySet[Loan]:
    return Loan.objects.filter(deleted_at__isnull=True).select_related(
        "contact",
        "loan_account",
        "interest_account",
        "accrued_interest_account",
        "bank_account",
        "disbursement_entry",
        "disbursement_account",
        "opening_entry",
    )


def _one(public_id: Any) -> Loan:
    found = _queryset().filter(public_id=public_id).first()
    if found is None:
        raise NotFound
    return found


def conflict(error: DjangoValidationError) -> Response:
    """409 ``{code, detail}`` for a refusal of the loan's state."""
    return Response(
        {
            "code": getattr(error, "code", None) or "finance.loan.refused",
            "detail": error.messages[0],
        },
        status=status.HTTP_409_CONFLICT,
    )


# ---- filters -------------------------------------------------------------------------------------


def _int(params: Any, name: str, default: int, low: int, high: int) -> int:
    raw = params.get(name)
    if raw in (None, ""):
        return default
    try:
        return max(low, min(high, int(raw)))
    except ValueError:
        raise ValidationError({name: [_("Use a whole number.")]}) from None


def filtered(params: Any) -> QuerySet[Loan]:
    loans = _queryset()
    statuses = [s for s in (params.get("status") or "").split(",") if s]
    if statuses:
        if any(s not in LoanStatus.values for s in statuses):
            raise ValidationError(
                {"status": [_("Use draft, active, paid_off, refinanced or written_off.")]}
            )
        loans = loans.filter(status__in=statuses)
    types = [t for t in (params.get("type") or "").split(",") if t]
    if types:
        if any(t not in LoanType.values for t in types):
            raise ValidationError({"type": [_("Choose a loan type from the list.")]})
        loans = loans.filter(type__in=types)
    direction = params.get("direction") or ""
    if direction:
        if direction not in LoanDirection.values:
            raise ValidationError({"direction": [_("Use borrowed or lent.")]})
        loans = loans.filter(direction=direction)
    archived = params.get("archived", "false")
    if archived == "false":
        loans = loans.filter(archived_at__isnull=True)
    elif archived == "true":
        loans = loans.filter(archived_at__isnull=False)
    elif archived != "all":
        raise ValidationError({"archived": [_("Use true, false or all.")]})
    text = (params.get("q") or "").strip()
    if text:
        kinds = [v for v, label in LoanType.choices if text.lower() in str(label).lower()]
        loans = loans.filter(
            Q(reference__icontains=text)
            | Q(name__icontains=text)
            | Q(contact__display_name__icontains=text)
            | Q(type__in=kinds)
        )
    ordering = (params.get("ordering") or "-created_at").strip()
    if ordering.lstrip("-") not in ORDERINGS:
        raise ValidationError(
            {"ordering": [_("Order by created_at, reference, principal or nominal_annual_rate.")]}
        )
    return loans.order_by(ordering, "pk")


# ---- input ---------------------------------------------------------------------------------------


class LoanWriteSerializer(serializers.Serializer[Any]):
    type = serializers.ChoiceField(choices=LoanType.choices, required=False)
    direction = serializers.ChoiceField(choices=LoanDirection.choices, required=False)
    contact = serializers.UUIDField(allow_null=True, required=False)
    reference = serializers.CharField(max_length=60, allow_blank=True, required=False)
    name = serializers.CharField(max_length=120, allow_blank=True, required=False)
    currency = serializers.CharField(max_length=3, required=False)
    principal = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    nominal_annual_rate = RateField(required=False)
    rate_type = serializers.ChoiceField(choices=RateType.choices, required=False)
    compounding = serializers.ChoiceField(choices=Compounding.choices, required=False)
    payment_frequency = serializers.ChoiceField(choices=PaymentFrequency.choices, required=False)
    term_months = serializers.IntegerField(allow_null=True, required=False, min_value=0)
    amortisation_months = serializers.IntegerField(allow_null=True, required=False, min_value=0)
    payment_type = serializers.ChoiceField(choices=PaymentType.choices, required=False)
    payment_amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, allow_null=True, required=False
    )
    balloon_amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, allow_null=True, required=False
    )
    disbursement_date = serializers.DateField(allow_null=True, required=False)
    first_payment_date = serializers.DateField(allow_null=True, required=False)
    roll_to_business_day = serializers.BooleanField(required=False)
    rate_change_basis = serializers.ChoiceField(choices=RateChangeBasis.choices, required=False)
    security_note = serializers.CharField(allow_blank=True, required=False)
    is_revolving = serializers.BooleanField(required=False)
    daily_balance_basis = serializers.BooleanField(required=False)
    loan_account = serializers.UUIDField(allow_null=True, required=False)
    interest_account = serializers.UUIDField(allow_null=True, required=False)
    accrued_interest_account = serializers.UUIDField(allow_null=True, required=False)
    bank_account = serializers.UUIDField(allow_null=True, required=False)
    #: The I-01 asset this loan financed (refused until Fixed assets is installed, FN-01-T12).
    financed_asset = serializers.UUIDField(allow_null=True, required=False)
    #: Create and link the proposed accounts on save (the preview's confirm).
    provision_accounts = serializers.BooleanField(required=False, default=False)


def _lookup(model: Any, ref: Any, field: str, message: str) -> Any:
    if ref is None:
        return None
    found = model.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ValidationError({field: [message]})
    return found


def apply(loan: Loan, data: dict[str, Any]) -> None:
    from numo9.contacts.models import Contact
    from numo9.ledger.models import Account

    for field in TERM_INPUTS:
        if field in data:
            setattr(loan, field, data[field])
    if "contact" in data:
        loan.contact = _lookup(
            Contact, data["contact"], "contact", _("This contact doesn't exist.")
        )
    for field in ACCOUNT_INPUTS:
        if field in data:
            setattr(
                loan, field, _lookup(Account, data[field], field, _("This account doesn't exist."))
            )
    if "financed_asset" in data:
        asset = resolve_asset(data["financed_asset"])
        loan.financed_asset_ref = asset.public_id if asset is not None else None


def save(loan: Loan, data: dict[str, Any], user: Any) -> Loan | Response:
    confirm = bool(data.pop("provision_accounts", False))
    with transaction.atomic():
        try:
            apply(loan, data)
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        try:
            loan.full_clean(exclude=["organisation", "created_by"])
            loan.save()
            if confirm:
                LoanAccountProvisioner(loan).apply(actor=user)
        except StatusRefused as refused:
            transaction.set_rollback(True)
            return conflict(refused)
        except DjangoValidationError as error:
            raise drf_errors(error) from None
    return _one(loan.public_id)


# ---- views ---------------------------------------------------------------------------------------


class LoanListView(APIView):
    queryset = Loan._base_manager.none()  # tenant sweep: rows of Loan

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_list",
        summary="Loans, filtered by status, type, direction, archived and search",
        parameters=[
            OpenApiParameter("status", str),
            OpenApiParameter("type", str),
            OpenApiParameter("direction", str, enum=LoanDirection.values),
            OpenApiParameter("archived", str, enum=["false", "true", "all"]),
            OpenApiParameter("q", str),
            OpenApiParameter("ordering", str),
            OpenApiParameter("limit", int),
            OpenApiParameter("offset", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        loans = filtered(params)
        limit = _int(params, "limit", DEFAULT_LIMIT, 1, MAX_LIMIT)
        offset = _int(params, "offset", 0, 0, 10**9)
        count = loans.count()
        page = list(loans[offset : offset + limit])
        live = Loan.objects.filter(deleted_at__isnull=True, archived_at__isnull=True)
        return Response(
            {
                "results": [summary(loan) for loan in page],
                "count": count,
                "next_offset": offset + limit if offset + limit < count else None,
                "status_counts": {s: live.filter(status=s).count() for s in LoanStatus.values},
            }
        )

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_create",
        summary="Add a draft loan (provision_accounts: create and link its accounts too)",
        request=LoanWriteSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = LoanWriteSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        if data.get("principal") is None:
            raise ValidationError(
                {
                    "principal": [
                        _("Enter the amount of the loan, above zero (for example 35,000.00).")
                    ]
                }
            )
        loan = Loan(organisation=current_org())
        loan.created_by_id = request.user.pk
        saved = save(loan, data, request.user)
        if isinstance(saved, Response):
            return saved
        return Response(detail(saved), status=201)


class LoanAccountPreviewView(APIView):
    """The accounts an unsaved loan would use (the editor's card before saving)."""

    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_account_preview",
        summary="The accounts an unsaved loan would use or create (nothing is saved)",
        request=LoanWriteSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = LoanWriteSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        data.pop("provision_accounts", None)
        loan = Loan(organisation=current_org(), principal=Decimal("1"))
        apply(loan, data)
        proposals = LoanAccountProvisioner(loan).preview()
        return Response(
            {
                "accounts": as_dicts(proposals),
                "needs_confirmation": any(p.action == "create" for p in proposals),
            }
        )


class LoanDetailView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="finance_loans_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(detail(_one(public_id)))

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_update",
        summary="Edit a loan (terms only while it is a draft: 409 finance.loan.terms_locked)",
        request=LoanWriteSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        incoming = LoanWriteSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        saved = save(loan, dict(incoming.validated_data), request.user)
        if isinstance(saved, Response):
            return saved
        return Response(detail(saved))

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_delete",
        summary="Delete a draft loan that has nothing posted (409 otherwise)",
        responses={204: None, 409: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        if (
            not loan.is_draft
            or loan.disbursement_entry_id is not None
            or loan.opening_source
            or loan.events.filter(deleted_at__isnull=True).exists()
        ):
            return conflict(
                StatusRefused(
                    _(
                        "%(loan)s has postings or is no longer a draft, so it can't be deleted. "
                        "Archive it once nothing is owed."
                    )
                    % {"loan": loan.label},
                    code="finance.loan.delete_refused",
                )
            )
        loan.soft_delete()
        return Response(status=204)


class LoanAccountsView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_accounts_preview",
        summary="The accounts this loan uses or would create",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        proposals = LoanAccountProvisioner(_one(public_id)).preview()
        return Response(
            {
                "accounts": as_dicts(proposals),
                "needs_confirmation": any(p.action == "create" for p in proposals),
            }
        )

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_accounts_confirm",
        summary="Create the proposed accounts and link them to the loan (audited)",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        try:
            LoanAccountProvisioner(loan).apply(actor=request.user)
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(detail(_one(public_id)))


class ActivateSerializer(serializers.Serializer[Any]):
    disburse = serializers.BooleanField(required=False, default=False)
    account = serializers.UUIDField(allow_null=True, required=False)
    not_duplicate = serializers.BooleanField(required=False, default=False)


class LoanActivateView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_activate",
        summary="Activate a draft loan (optionally posting its disbursement in the same step)",
        request=ActivateSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.ledger.models import Account

        loan = _one(public_id)
        incoming = ActivateSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        account = _lookup(Account, data.get("account"), "account", _("This account doesn't exist."))
        try:
            with transaction.atomic():
                active = loan_status.activate(loan, user=request.user)
                if data["disburse"]:
                    disburse(
                        active,
                        account=account,
                        user=request.user,
                        not_duplicate=data["not_duplicate"],
                    )
        except (StatusRefused, DisbursementRefused) as refused:
            return conflict(refused)
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(detail(_one(public_id)))


class StatusSerializer(serializers.Serializer[Any]):
    status = serializers.ChoiceField(
        choices=[LoanStatus.PAID_OFF, LoanStatus.REFINANCED, LoanStatus.WRITTEN_OFF]
    )
    reason = serializers.CharField(allow_blank=True, required=False, default="", max_length=500)


class LoanStatusView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_status",
        summary="Mark an active loan paid off, refinanced or written off (with a reason)",
        request=StatusSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        incoming = StatusSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        try:
            loan_status.CHANGES[data["status"]](loan, reason=data["reason"], user=request.user)
        except StatusRefused as refused:
            return conflict(refused)
        return Response(detail(_one(public_id)))


class _ArchiveView(APIView):
    queryset = Loan._base_manager.none()
    archive = True

    def _change(self, request: Request, public_id: Any) -> Response:
        loan = _one(public_id)
        try:
            if self.archive:
                loan_status.archive(loan, user=request.user)
            else:
                loan_status.restore(loan, user=request.user)
        except StatusRefused as refused:
            return conflict(refused)
        return Response(detail(_one(public_id)))


class LoanArchiveView(_ArchiveView):
    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_archive",
        summary="Archive a loan with nothing owed",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self._change(request, public_id)


class LoanRestoreView(_ArchiveView):
    archive = False

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_restore",
        summary="Bring an archived loan back to the list",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self._change(request, public_id)


class DisbursementSerializer(serializers.Serializer[Any]):
    account = serializers.UUIDField(allow_null=True, required=False)
    date = serializers.DateField(allow_null=True, required=False)
    entry = serializers.UUIDField(allow_null=True, required=False)
    not_duplicate = serializers.BooleanField(required=False, default=False)


def _journal(ref: Any, field: str) -> Any:
    from numo9.ledger.models import JournalEntry

    if ref is None:
        return None
    found = JournalEntry.objects.filter(public_id=ref).first()
    if found is None:
        raise ValidationError({field: [_("This journal doesn't exist.")]})
    return found


class LoanDisbursementView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_disbursement",
        summary="Post the disbursement once, or link the posted entry that holds it",
        request=DisbursementSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.ledger.models import Account

        loan = _one(public_id)
        incoming = DisbursementSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        entry = _journal(data.get("entry"), "entry")
        try:
            if entry is not None:
                link_disbursement(loan, entry, user=request.user)
            else:
                disburse(
                    loan,
                    account=_lookup(
                        Account, data.get("account"), "account", _("This account doesn't exist.")
                    ),
                    date=data.get("date"),
                    user=request.user,
                    not_duplicate=data["not_duplicate"],
                )
        except DisbursementRefused as refused:
            return conflict(refused)
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(detail(_one(public_id)))


class OpeningSerializer(serializers.Serializer[Any]):
    balance = serializers.DecimalField(max_digits=18, decimal_places=2)
    as_of = serializers.DateField()
    next_payment_date = serializers.DateField(allow_null=True, required=False)
    remaining_payments = serializers.IntegerField(allow_null=True, required=False)
    offset_account = serializers.UUIDField(allow_null=True, required=False)
    entry = serializers.UUIDField(allow_null=True, required=False)
    reason = serializers.CharField(allow_blank=True, required=False, default="")


class LoanOpeningView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_opening_balance",
        summary="Record an existing loan's balance (conversion balances, posted or linked)",
        request=OpeningSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.ledger.models import Account

        loan = _one(public_id)
        incoming = OpeningSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        try:
            onboard_existing(
                loan,
                balance=data["balance"],
                as_of=data["as_of"],
                next_payment_date=data.get("next_payment_date"),
                remaining_payments=data.get("remaining_payments"),
                offset_account=_lookup(
                    Account,
                    data.get("offset_account"),
                    "offset_account",
                    _("This account doesn't exist."),
                ),
                link_entry=_journal(data.get("entry"), "entry"),
                reason=data["reason"],
                user=request.user,
            )
        except DisbursementRefused as refused:
            return conflict(refused)
        except DjangoValidationError as error:
            if getattr(error, "code", None):
                return conflict(error)
            raise drf_errors(error) from None
        return Response(detail(_one(public_id)))


EVENT_KINDS = ("draw", "repayment", "rate_change", "fee")


class EventSerializer(serializers.Serializer[Any]):
    kind = serializers.ChoiceField(choices=EVENT_KINDS)
    date = serializers.DateField()
    amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, allow_null=True, required=False
    )
    account = serializers.UUIDField(allow_null=True, required=False)
    memo = serializers.CharField(allow_blank=True, required=False, default="", max_length=200)
    new_rate = RateField(required=False)
    reason = serializers.CharField(allow_blank=True, required=False, default="", max_length=500)
    description = serializers.CharField(
        allow_blank=True, required=False, default="", max_length=200
    )
    treatment = serializers.ChoiceField(choices=FeeTreatment.choices, required=False)


def timeline(loan: Loan) -> list[dict[str, Any]]:
    """The loan's events, oldest first."""
    from numo9.audit.models import AuditEvent

    rows: list[dict[str, Any]] = []
    if loan.disbursement_entry is not None:
        entry = loan.disbursement_entry
        rows.append(
            {
                "kind": "disbursement",
                "date": entry.date,
                "amount": _money(loan.principal),
                "entry": _entry(entry),
                "linked": loan.disbursement_linked,
            }
        )
    if loan.opening_source:
        rows.append(
            {
                "kind": "opening_balance",
                "date": loan.opening_balance_date,
                "amount": _money(loan.opening_balance),
                "entry": _entry(loan.opening_entry),
                "source": loan.opening_source,
            }
        )
    for event in loan.events.filter(deleted_at__isnull=True).select_related("entry", "account"):
        rows.append(
            {
                "id": str(event.public_id),
                "kind": event.kind,
                "date": event.date,
                "amount": _money(event.amount),
                "account": _account(event.account),
                "memo": event.memo,
                "entry": _entry(event.entry),
            }
        )
    for change in loan.rate_changes.filter(deleted_at__isnull=True):
        rows.append(
            {
                "id": str(change.public_id),
                "kind": "rate_change",
                "date": change.effective_date,
                "new_rate": f"{change.new_rate:.4f}",
                "reason": change.reason,
            }
        )
    for fee in loan.fees.filter(deleted_at__isnull=True):
        rows.append(
            {
                "id": str(fee.public_id),
                "kind": "fee",
                "date": fee.date,
                "amount": _money(fee.amount),
                "description": fee.description,
                "treatment": fee.treatment,
            }
        )
    for audit in AuditEvent.objects.filter(
        action="finance.loan.status_changed", object_id=str(loan.public_id)
    ).order_by("id"):
        rows.append(
            {
                "kind": "status",
                "date": timezone.localtime(audit.created_at).date(),
                "from": audit.meta.get("from"),
                "to": audit.meta.get("to"),
                "reason": audit.meta.get("reason", ""),
            }
        )
    return sorted(rows, key=lambda r: (r["date"] or dt.date.min, r["kind"]))


class LoanEventsView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_events",
        summary="The loan's events: disbursement, opening balance, draws, repayments, rate "
        "changes, fees and status changes",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response({"results": timeline(_one(public_id))})

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_events_create",
        summary="Record a draw, repayment, rate change or fee",
        request=EventSerializer,
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.ledger.models import Account

        loan = _one(public_id)
        incoming = EventSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        kind = data["kind"]
        try:
            with transaction.atomic():
                if kind in (LoanEventKind.DRAW, LoanEventKind.REPAYMENT):
                    if data.get("amount") is None:
                        raise ValidationError({"amount": [_("Enter an amount above zero.")]})
                    record = record_draw if kind == LoanEventKind.DRAW else record_repayment
                    record(
                        loan,
                        data["amount"],
                        data["date"],
                        account=_lookup(
                            Account,
                            data.get("account"),
                            "account",
                            _("This account doesn't exist."),
                        ),
                        memo=data["memo"],
                        user=request.user,
                    )
                elif kind == "rate_change":
                    if loan.status != LoanStatus.ACTIVE:
                        raise StatusRefused(
                            _(
                                "A rate change is recorded on an active loan. While %(loan)s is "
                                "a draft, edit its rate directly."
                            )
                            % {"loan": loan.label},
                            code="finance.loan.rate_change_not_active",
                        )
                    change = LoanRateChange(
                        organisation=loan.organisation,
                        loan=loan,
                        effective_date=data["date"],
                        new_rate=data.get("new_rate"),
                        reason=data["reason"].strip(),
                        created_by_id=request.user.pk,
                    )
                    change.full_clean(exclude=["organisation", "loan", "created_by"])
                    change.save()
                    _recalculate_rate_change(loan, change, request.user)
                else:
                    fee = LoanFee(
                        organisation=loan.organisation,
                        loan=loan,
                        description=data["description"].strip(),
                        amount=data.get("amount"),
                        treatment=data.get("treatment") or FeeTreatment.EXPENSE,
                        date=data["date"],
                        created_by_id=request.user.pk,
                    )
                    fee.full_clean(exclude=["organisation", "loan", "created_by"])
                    fee.save()
        except (DisbursementRefused, StatusRefused, RecalculationRefused) as refused:
            return conflict(refused)
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response({"results": timeline(_one(public_id))}, status=201)


def _recalculate_rate_change(loan: Loan, change: LoanRateChange, user: Any) -> None:
    """A rate change of an active loan with a periodic schedule makes its next schedule version
    (FN-02-T10); a revolving line of credit's interest picks the change up by itself."""
    from .schedule import RateChange
    from .schedules import NotPeriodic, commit

    try:
        commit(
            loan,
            RateChange(change.effective_date, change.new_rate / Decimal(100)),
            change.reason,
            user,
        )
    except NotPeriodic:
        return


# ---- documents (FN-01-T12, A-06 attachments) ----------------------------------------------

RECORD_TYPE = "finance.Loan"


def documents_of(loan: Loan) -> list[Any]:
    from numo9.files import attachments

    return list(attachments.attachments_of(RECORD_TYPE, loan.public_id))


class DocumentSerializer(serializers.Serializer[Any]):
    document = serializers.UUIDField()


class LoanDocumentsView(APIView):
    """``GET`` / ``POST finance/loans/<id>/documents``: the loan's contract and other documents,
    attached through A-06 (uploaded first, scanned; a quarantined file is refused)."""

    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_documents",
        summary="The documents attached to the loan (contract…), newest first",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.files.serializers import AttachmentSerializer

        links = documents_of(_one(public_id))
        return Response({"results": AttachmentSerializer(links, many=True).data})

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_documents_attach",
        summary="Attach an uploaded document (the signed contract…) to the loan",
        request=DocumentSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.files import attachments
        from numo9.files.api import get_document
        from numo9.files.serializers import AttachmentSerializer

        loan = _one(public_id)
        incoming = DocumentSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        document = get_document(incoming.validated_data["document"])
        link = attachments.attach(document, RECORD_TYPE, loan.public_id, user=request.user)
        return Response(AttachmentSerializer(link).data, status=201)


class LoanDocumentDetailView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_documents_detach",
        summary="Detach a document from the loan (it stays in the documents inbox)",
        responses={204: None},
    )
    def delete(self, request: Request, org: Any, public_id: Any, attachment_id: Any) -> Response:
        from numo9.files import attachments

        loan = _one(public_id)
        link = next((a for a in documents_of(loan) if a.public_id == attachment_id), None)
        if link is None:
            raise NotFound
        attachments.detach(link)
        return Response(status=204)
