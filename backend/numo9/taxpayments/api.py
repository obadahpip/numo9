"""Tax-payment endpoints (G-09-T27), under ``/api/v1/o/<org>/tax-payments/`` — feature
``tax.payments`` (read for GET, write for POST); obligations of the payroll types
(``payroll_remittance``, ``prov_payroll``) also need ``payroll.core`` (a 402 naming Payroll;
the list leaves them out and says so in ``gated`` — never silently).

- ``GET obligations/`` — the Tax Payments screen: obligations with their in-flight payment, the
  tab each belongs to (``owing`` / ``scheduled`` / ``in_progress`` / ``paid``) and the counts;
  filters ``?tab=``, ``?kind=``, ``?registration=<id>``, ``?status=``; the route (provider,
  bank file or assisted only), the bank accounts a payment may come from, what the person may do
  (``can.initiate`` / ``can.approve``). Permission ``tax.payments.view``.
- ``GET obligations/<id>`` — one obligation: its payments, the pre-flight checks
  (``?amount=&source_account=&payment_date=``), the assisted route's copy payload and the review
  data. ``tax.payments.view``.
- ``POST obligations/<id>/record`` ``{"paid_on", "confirmation_no", "source_account", "amount"?,
  "confirm_duplicate"?}`` — "I've paid — record it" (assisted route): 201 with the payment
  (confirmed, posted). ``tax.payments.initiate``.
- ``GET payments/`` — the payments (newest first; ``?status=``, ``?obligation=``).
  ``tax.payments.view``.
- ``POST payments/`` ``{"obligation", "amount"?, "source_account"?, "payment_date"?,
  "scheduled_for"?, "totp_code"?}`` — pay: the pre-flight errors refuse it (400
  ``taxpayments.preflight`` with the checks); over the person's A-03 limit it waits for approval;
  within it, it is sent through the route (provider / bank file). 201 with the payment; a double
  submit answers **200 with the existing payment** (``created: false`` and the §3.5 sentence);
  ``scheduled_for`` schedules it (pay later). An organisation on the assisted route only gets 400
  ``taxpayments.provider.assisted`` (record the payment instead). ``tax.payments.initiate``.
- ``GET payments/<id>`` — the payment with its status timeline, confirmation, receipt, journal
  and actions; ``GET payments/<id>/status`` — the light status a screen polls.
- ``POST payments/<id>/approve`` (``tax.payments.approve``; never the initiator), ``…/cancel``
  ``{"reason"?}``, ``…/send`` (send an initiated payment again — same idempotency key),
  ``…/retry`` (a failed or cancelled payment: a new attempt for what is still owing),
  ``GET …/bank-file`` (the bill-payment file; the payment becomes submitted) and
  ``POST …/bank-confirm`` ``{"bank_reference"}`` — ``tax.payments.initiate``.

Errors: 400 with the ``taxpayments.*`` code of the refusal; 403 ``step_up_required`` (a fresh TOTP
code for payments ≥ the threshold), ``approval.self_approval`` / ``approval.limit_exceeded``
(A-03); 402 when the package lacks Tax (or Payroll for payroll obligations). Another
organisation's obligation or payment is a 404.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import not_in_package, requires_feature
from numo9.catalogue.entitlements import get_resolver
from numo9.orgsettings.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.taxproviders.interface import ProviderError, resolve_route
from numo9.tenancy.context import current_org

from . import preflight
from .models import (
    IN_FLIGHT,
    ZERO,
    ObligationKind,
    ObligationStatus,
    PaymentStatus,
    TaxObligation,
    TaxPayment,
    TaxPaymentError,
)
from .permissions import PAYMENTS_APPROVE, PAYMENTS_INITIATE, PAYMENTS_VIEW

READ = "tax.payments.read"
WRITE = "tax.payments.write"
PAYROLL_READ = "payroll.core.read"
PAYROLL_WRITE = "payroll.core.write"
PAYROLL_KINDS = frozenset({ObligationKind.PAYROLL_REMITTANCE, ObligationKind.PROV_PAYROLL})

TABS = ("owing", "scheduled", "in_progress", "paid")


# ---- data ------------------------------------------------------------------------------------


def _money(value: Any) -> str:
    return f"{Decimal(value):.2f}"


def _date(value: dt.date | None) -> str | None:
    return value.isoformat() if value else None


def _person(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"id": str(user.public_id), "name": user.name or user.email}


def _bank(bank: Any) -> dict[str, str] | None:
    if bank is None:
        return None
    return {"id": str(bank.public_id), "name": bank.display_name}


def tab_of(obligation: TaxObligation, active: TaxPayment | None) -> str:
    if active is not None:
        return "scheduled" if active.status == PaymentStatus.SCHEDULED else "in_progress"
    if obligation.status in (ObligationStatus.PAID, ObligationStatus.NOTHING_OWING):
        return "paid"
    return "owing"


def payment_summary(payment: TaxPayment) -> dict[str, Any]:
    return {
        "id": str(payment.public_id),
        "status": payment.status,
        "status_label": str(payment.get_status_display()),
        "amount": _money(payment.amount),
        "route": payment.route,
        "scheduled_for": _date(payment.scheduled_for),
        "initiated_by": _person(payment.initiated_by),
        "created_at": payment.created_at.isoformat(),
    }


def obligation_row(obligation: TaxObligation, active: TaxPayment | None) -> dict[str, Any]:
    registration = obligation.registration
    return {
        "id": str(obligation.public_id),
        "kind": obligation.kind,
        "kind_label": str(obligation.get_kind_display()),
        "agency": obligation.agency,
        "agency_label": str(obligation.get_agency_display()),
        "label": obligation.label,
        "registration": str(registration.public_id) if registration is not None else None,
        "program_account": obligation.program_account,
        "period_start": _date(obligation.period_start),
        "period_end": _date(obligation.period_end),
        "due_date": obligation.due_date.isoformat(),
        "amount_due": _money(obligation.amount_due),
        "paid_elsewhere": _money(obligation.paid_elsewhere),
        "amount_paid": _money(obligation.amount_paid),
        "balance": _money(obligation.balance),
        "status": obligation.status,
        "status_label": str(obligation.get_status_display()),
        "return_filed": obligation.return_filed,
        "payable": active is None and Decimal(obligation.balance) > ZERO,
        "in_flight": payment_summary(active) if active is not None else None,
        "tab": tab_of(obligation, active),
    }


def payment_row(payment: TaxPayment) -> dict[str, Any]:
    obligation = payment.obligation
    journal = payment.journal
    details = payment.details or {}
    return {
        **payment_summary(payment),
        "obligation": {
            "id": str(obligation.public_id),
            "label": obligation.label,
            "kind": obligation.kind,
            "agency": obligation.agency,
            "program_account": obligation.program_account,
            "due_date": obligation.due_date.isoformat(),
        },
        "currency": payment.currency,
        "route_label": str(payment.get_route_display()),
        "provider_key": payment.provider_key,
        "provider_ref": payment.provider_ref,
        "attempt_no": payment.attempt_no,
        "confirmation_no": payment.confirmation_no,
        "failure_reason": payment.failure_reason,
        "source_account": _bank(payment.source_account),
        "payment_date": _date(payment.payment_date),
        "journal": (
            {"id": str(journal.public_id), "number": journal.number}
            if journal is not None
            else None
        ),
        "receipt": (
            {"id": str(payment.receipt.public_id), "name": payment.receipt.name}
            if payment.receipt is not None
            else None
        ),
        "approved_by": _person(payment.approved_by),
        "submitted_at": payment.submitted_at.isoformat() if payment.submitted_at else None,
        "confirmed_at": payment.confirmed_at.isoformat() if payment.confirmed_at else None,
        "next_step": details.get("next_step"),
        "posting_error": details.get("posting_error", ""),
        "bank_file": (details.get("artifact") or {}).get("name") or None,
    }


def timeline_rows(payment: TaxPayment) -> list[dict[str, Any]]:
    from .history import timeline
    from .models import EventSource

    labels = dict(PaymentStatus.choices)
    sources = dict(EventSource.choices)
    keep = ("confirmation_no", "failure_reason", "provider_ref", "payment_date")
    return [
        {
            "from": event.from_status or None,
            "from_label": str(labels[event.from_status]) if event.from_status else None,
            "to": event.to_status,
            "to_label": str(labels[event.to_status]),
            "source": event.source,
            "source_label": str(sources.get(event.source, event.source)),
            "actor": _person(event.actor),
            "note": event.note,
            "at": event.created_at.isoformat(),
            "data": {key: value for key, value in (event.data or {}).items() if key in keep},
        }
        for event in timeline(payment)
    ]


def payment_can(payment: TaxPayment, user: Any) -> dict[str, bool]:
    organisation = payment.organisation
    initiate = has_perm(user, organisation, PAYMENTS_INITIATE.key)
    approve = has_perm(user, organisation, PAYMENTS_APPROVE.key)
    bank_file = payment.route == "bank_file" and bool(payment.provider_ref)
    return {
        "approve": approve
        and payment.status == PaymentStatus.AWAITING_APPROVAL
        and payment.initiated_by_id != getattr(user, "pk", None),
        "cancel": initiate and not payment.is_final,
        "send": initiate
        and payment.status == PaymentStatus.INITIATED
        and not payment.provider_ref
        and payment.route != "assisted",
        "retry": initiate
        and payment.status in (PaymentStatus.FAILED, PaymentStatus.CANCELLED)
        and _active(payment.obligation) is None
        and Decimal(payment.obligation.balance) > ZERO,
        "download_bank_file": initiate
        and bank_file
        and payment.status in (PaymentStatus.INITIATED, PaymentStatus.SUBMITTED),
        "confirm_bank": initiate and bank_file and payment.status == PaymentStatus.SUBMITTED,
    }


def payment_detail(payment: TaxPayment, user: Any) -> dict[str, Any]:
    return {
        **payment_row(payment),
        "timeline": timeline_rows(payment),
        "can": payment_can(payment, user),
    }


def route_info(organisation: Any) -> dict[str, Any]:
    try:
        route = resolve_route(organisation)
    except ProviderError as error:
        return {"route": "unavailable", "provider_key": "", "label": "", "message": str(error)}
    provider = route.provider
    return {
        "route": route.route,
        "provider_key": route.provider_key,
        "label": str(getattr(provider, "label", "") or route.provider_key) if provider else "",
        "sandbox": bool(getattr(provider, "sandbox", False)) if provider else False,
        "default_source_account": _default_bank(organisation, route.source_account_id),
    }


def _default_bank(organisation: Any, pk: int | None) -> dict[str, str] | None:
    from numo9.banking.models import BankAccount

    if pk is None:
        return None
    return _bank(BankAccount.objects.filter(pk=pk, deleted_at__isnull=True).first())


def bank_accounts() -> list[dict[str, str]]:
    from numo9.banking.models import BankAccount

    rows = BankAccount.objects.filter(deleted_at__isnull=True, archived_at__isnull=True)
    return [row for row in (_bank(b) for b in rows.order_by("display_name")) if row]


def _active(obligation: TaxObligation) -> TaxPayment | None:
    found: TaxPayment | None = (
        TaxPayment.objects.filter(
            obligation=obligation, status__in=IN_FLIGHT, deleted_at__isnull=True
        )
        .select_related("initiated_by")
        .order_by("created_at")
        .first()
    )
    return found


# ---- helpers ---------------------------------------------------------------------------------


def payroll_allowed(write: bool = False) -> bool:
    return bool(get_resolver().allows(current_org(), PAYROLL_WRITE if write else PAYROLL_READ))


def guard_kind(obligation: TaxObligation, *, write: bool = False) -> None:
    """402 naming Payroll for a payroll obligation when the package lacks it."""
    if obligation.kind in PAYROLL_KINDS and not payroll_allowed(write):
        raise not_in_package(PAYROLL_WRITE if write else PAYROLL_READ)


def _obligation(public_id: Any) -> TaxObligation:
    found: TaxObligation | None = (
        TaxObligation.objects.select_related("registration", "organisation")
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound()
    return found


def _payment(public_id: Any) -> TaxPayment:
    found: TaxPayment | None = (
        TaxPayment.objects.select_related(
            "obligation",
            "organisation",
            "journal",
            "receipt",
            "source_account",
            "initiated_by",
            "approved_by",
        )
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound()
    return found


def _source_account(value: Any) -> Any:
    from numo9.banking.models import BankAccount

    if value in (None, ""):
        return None
    found = BankAccount.objects.filter(public_id=value, deleted_at__isnull=True).first()
    if found is None:
        raise serializers.ValidationError(
            {"source_account": [_("Choose one of this organisation's bank accounts.")]},
            code="taxpayments.source_account",
        )
    return found


def _amount(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError) as error:
        raise serializers.ValidationError(
            {"amount": [_("Enter an amount like 1234.56.")]}, code="taxpayments.amount"
        ) from error


def _refused(error: DjangoValidationError) -> serializers.ValidationError:
    return drf_errors(error)


def _in_progress_message(payment: TaxPayment) -> str:
    from django.utils import timezone

    started = timezone.localtime(payment.created_at).strftime("%H:%M")
    who = payment.initiated_by.name if payment.initiated_by is not None else _("Numo9")
    return _(
        "This payment is already in progress (started %(time)s by %(person)s). We'll update this "
        "page when it's confirmed."
    ) % {"time": started, "person": who}


# ---- obligations -------------------------------------------------------------------------------


class ObligationListView(APIView):
    queryset = TaxObligation._base_manager.none()

    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="taxpayments_obligations_list",
        summary="Tax amounts owing, by tab, with their in-flight payment",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        if organisation is None:  # the org URL resolved it (tenant middleware)
            raise NotFound()
        rows = TaxObligation.objects.filter(deleted_at__isnull=True).select_related(
            "registration", "organisation"
        )
        gated: list[dict[str, Any]] = []
        if not payroll_allowed():
            hidden = rows.filter(kind__in=list(PAYROLL_KINDS)).count()
            rows = rows.exclude(kind__in=list(PAYROLL_KINDS))
            if hidden:
                error = not_in_package(PAYROLL_READ)
                gated.append({**getattr(error, "extra", {}), "hidden": hidden})
        params = request.query_params
        if params.get("kind"):
            rows = rows.filter(kind=params["kind"])
        if params.get("status"):
            rows = rows.filter(status=params["status"])
        if params.get("registration"):
            rows = rows.filter(registration__public_id=params["registration"])
        active: dict[int, TaxPayment] = {}
        for payment in (
            TaxPayment.objects.filter(status__in=IN_FLIGHT, deleted_at__isnull=True)
            .select_related("initiated_by")
            .order_by("created_at")
        ):
            active.setdefault(payment.obligation_id, payment)
        items = [
            obligation_row(row, active.get(row.pk)) for row in rows.order_by("due_date", "kind")
        ]
        counts = {tab: sum(1 for item in items if item["tab"] == tab) for tab in TABS}
        tab = params.get("tab")
        if tab in TABS:
            items = [item for item in items if item["tab"] == tab]
        owing = sum(
            (
                Decimal(item["balance"])
                for item in items
                if item["tab"] == "owing" and item["payable"]
            ),
            ZERO,
        )
        return Response(
            {
                "results": items,
                "counts": counts,
                "owing_total": _money(owing),
                "gated": gated,
                "route": route_info(organisation),
                "bank_accounts": bank_accounts(),
                "kinds": [{"value": v, "label": str(label)} for v, label in ObligationKind.choices],
                "can": {
                    "initiate": has_perm(request.user, organisation, PAYMENTS_INITIATE.key),
                    "approve": has_perm(request.user, organisation, PAYMENTS_APPROVE.key),
                },
            }
        )


class ObligationDetailView(APIView):
    queryset = TaxObligation._base_manager.none()

    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="taxpayments_obligation_detail",
        summary="One obligation: payments, pre-flight checks, assisted route, review data",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .assisted import assisted_payload

        obligation = _obligation(public_id)
        guard_kind(obligation)
        params = request.query_params
        source = _source_account(params.get("source_account"))
        try:
            day = (
                dt.date.fromisoformat(params["payment_date"])
                if params.get("payment_date")
                else None
            )
        except ValueError:
            day = None
        checks = preflight.run(
            obligation,
            amount=_amount(params.get("amount")),
            source_account=source,
            payment_date=day,
            user=request.user,
        )
        payments = (
            TaxPayment.objects.filter(obligation=obligation, deleted_at__isnull=True)
            .select_related("obligation", "journal", "receipt", "source_account", "initiated_by")
            .order_by("-created_at")
        )
        language = getattr(request, "LANGUAGE_CODE", "") or "en"
        return Response(
            {
                **obligation_row(obligation, _active(obligation)),
                "details": obligation.details,
                "payments": [payment_row(p) for p in payments],
                "preflight": checks.as_dict(),
                "assisted": assisted_payload(obligation, language),
                "route": route_info(obligation.organisation),
                "bank_accounts": bank_accounts(),
                "can": {
                    "initiate": has_perm(
                        request.user, obligation.organisation, PAYMENTS_INITIATE.key
                    ),
                },
            }
        )


class TaxPaymentRecordSerializer(serializers.Serializer[Any]):
    paid_on = serializers.DateField()
    confirmation_no = serializers.CharField(max_length=60, allow_blank=True)
    source_account = serializers.CharField(allow_blank=True, allow_null=True)
    amount = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    confirm_duplicate = serializers.BooleanField(required=False, default=False)


class ObligationRecordView(APIView):
    queryset = TaxObligation._base_manager.none()

    @requires_permission(PAYMENTS_INITIATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="taxpayments_obligation_record",
        summary="Record a payment made on the CRA or Revenu Québec site (assisted route)",
        request=TaxPaymentRecordSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .assisted import record_payment

        obligation = _obligation(public_id)
        guard_kind(obligation, write=True)
        body = TaxPaymentRecordSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        values = body.validated_data
        try:
            payment = record_payment(
                obligation,
                request.user,
                paid_on=values["paid_on"],
                confirmation_no=values["confirmation_no"],
                source_account=_source_account(values.get("source_account")),
                amount=_amount(values.get("amount")),
                confirm_duplicate=values.get("confirm_duplicate", False),
            )
        except DjangoValidationError as error:
            raise _refused(error) from error
        return Response(
            payment_detail(_payment(payment.public_id), request.user),
            status=status.HTTP_201_CREATED,
        )


# ---- payments ----------------------------------------------------------------------------------


class TaxPaymentPaySerializer(serializers.Serializer[Any]):
    obligation = serializers.UUIDField()
    amount = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    source_account = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    payment_date = serializers.DateField(required=False, allow_null=True)
    scheduled_for = serializers.DateField(required=False, allow_null=True)
    totp_code = serializers.CharField(required=False, allow_blank=True, max_length=12)


def _send(payment: TaxPayment, user: Any) -> tuple[TaxPayment, dict[str, str] | None]:
    """Send an initiated payment; a provider error leaves it initiated and is returned."""
    from .provider_route import send

    try:
        return send(payment, user), None
    except TaxPaymentError as error:
        item = next(iter(error.error_dict.values()))[0]
        return payment, {"code": item.code or "taxpayments.provider", "message": item.messages[0]}


def pay(
    obligation: TaxObligation,
    user: Any,
    *,
    amount: Decimal | None,
    source_account: Any,
    payment_date: dt.date | None,
    scheduled_for: dt.date | None,
    totp_code: str | None,
) -> Response:
    """The pay flow of ``POST payments/`` and ``…/retry`` (module docstring)."""
    from .approvals import request_payment
    from .scheduling import schedule_payment

    options: dict[str, Any] = {"amount": amount, "source_account": source_account}
    try:
        if scheduled_for is not None:
            started = schedule_payment(
                obligation, user, scheduled_for, totp_code=totp_code, **options
            )
        else:
            route = route_info(obligation.organisation)
            if route["route"] == "assisted_only":
                raise TaxPaymentError.on(
                    "route",
                    _(
                        "This organisation pays on the CRA or Revenu Québec site: record the "
                        "payment here."
                    ),
                    "taxpayments.provider.assisted",
                )
            existing = _active(obligation)
            if existing is None:
                checks = preflight.run(
                    obligation,
                    amount=amount,
                    source_account=source_account,
                    payment_date=payment_date,
                    user=user,
                )
                if not checks.can_pay:
                    return Response(
                        {
                            "code": "taxpayments.preflight",
                            "detail": _("Fix the items below before paying."),
                            **checks.as_dict(),
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            started = request_payment(
                obligation, user, totp_code=totp_code, payment_date=payment_date, **options
            )
    except DjangoValidationError as error:
        raise _refused(error) from error
    payment = started.payment
    if not started.created:
        return Response(
            {
                "created": False,
                "message": _in_progress_message(_payment(payment.public_id)),
                "payment": payment_detail(_payment(payment.public_id), user),
            },
            status=status.HTTP_200_OK,
        )
    send_error = None
    if payment.status == PaymentStatus.INITIATED:
        payment, send_error = _send(payment, user)
    return Response(
        {
            "created": True,
            "send_error": send_error,
            "payment": payment_detail(_payment(payment.public_id), user),
        },
        status=status.HTTP_201_CREATED,
    )


class PaymentListView(APIView):
    queryset = TaxPayment._base_manager.none()

    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="taxpayments_payments_list",
        summary="Tax payments, newest first",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = TaxPayment.objects.filter(deleted_at__isnull=True).select_related(
            "obligation", "journal", "receipt", "source_account", "initiated_by", "approved_by"
        )
        if not payroll_allowed():
            rows = rows.exclude(obligation__kind__in=list(PAYROLL_KINDS))
        params = request.query_params
        if params.get("status"):
            rows = rows.filter(status=params["status"])
        if params.get("obligation"):
            rows = rows.filter(obligation__public_id=params["obligation"])
        return Response({"results": [payment_row(p) for p in rows.order_by("-created_at")[:200]]})

    @requires_permission(PAYMENTS_INITIATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="taxpayments_payments_create",
        summary="Pay a tax obligation (idempotent: a double submit returns the payment)",
        request=TaxPaymentPaySerializer,
        responses={
            200: OpenApiTypes.OBJECT,
            201: OpenApiTypes.OBJECT,
            400: OpenApiTypes.OBJECT,
            403: OpenApiTypes.OBJECT,
        },
    )
    def post(self, request: Request, org: Any) -> Response:
        body = TaxPaymentPaySerializer(data=request.data)
        body.is_valid(raise_exception=True)
        values = body.validated_data
        obligation = _obligation(values["obligation"])
        guard_kind(obligation, write=True)
        return pay(
            obligation,
            request.user,
            amount=_amount(values.get("amount")),
            source_account=_source_account(values.get("source_account")),
            payment_date=values.get("payment_date"),
            scheduled_for=values.get("scheduled_for"),
            totp_code=values.get("totp_code") or None,
        )


class PaymentDetailView(APIView):
    queryset = TaxPayment._base_manager.none()

    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="taxpayments_payment_detail",
        summary="One tax payment: timeline, confirmation, receipt, journal, actions",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        payment = _payment(public_id)
        guard_kind(payment.obligation)
        return Response(payment_detail(payment, request.user))


class PaymentStatusView(APIView):
    queryset = TaxPayment._base_manager.none()

    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="taxpayments_payment_status",
        summary="A tax payment's current status (what a screen polls)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        payment = _payment(public_id)
        guard_kind(payment.obligation)
        return Response(
            {
                "id": str(payment.public_id),
                "status": payment.status,
                "status_label": str(payment.get_status_display()),
                "confirmation_no": payment.confirmation_no,
                "failure_reason": payment.failure_reason,
                "final": payment.is_final,
                "receipt": payment.receipt_id is not None,
                "updated_at": payment.updated_at.isoformat(),
            }
        )


class TaxPaymentCancelSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300)


class TaxPaymentBankConfirmSerializer(serializers.Serializer[Any]):
    bank_reference = serializers.CharField(max_length=60, allow_blank=True)


class TaxPaymentRetrySerializer(serializers.Serializer[Any]):
    totp_code = serializers.CharField(required=False, allow_blank=True, max_length=12)


class _PaymentAction(APIView):
    queryset = TaxPayment._base_manager.none()

    def act(self, request: Request, payment: TaxPayment) -> Response:  # pragma: no cover
        raise NotImplementedError

    def handle_action(self, request: Request, public_id: Any) -> Response:
        payment = _payment(public_id)
        guard_kind(payment.obligation, write=True)
        try:
            return self.act(request, payment)
        except DjangoValidationError as error:
            raise _refused(error) from error


class PaymentApproveView(_PaymentAction):
    @requires_permission(PAYMENTS_APPROVE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="taxpayments_payment_approve",
        summary="Approve a tax payment over the initiator's limit (never one's own) and send it",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.handle_action(request, public_id)

    def act(self, request: Request, payment: TaxPayment) -> Response:
        from .approvals import approve

        approved = approve(payment, request.user)
        send_error = None
        if approved.status == PaymentStatus.INITIATED and approved.scheduled_for is None:
            approved, send_error = _send(approved, request.user)
        return Response(
            {
                "send_error": send_error,
                "payment": payment_detail(_payment(approved.public_id), request.user),
            }
        )


class PaymentCancelView(_PaymentAction):
    @requires_permission(PAYMENTS_INITIATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="taxpayments_payment_cancel",
        summary="Cancel a tax payment (scheduled, awaiting approval, initiated; submitted when "
        "the provider allows)",
        request=TaxPaymentCancelSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.handle_action(request, public_id)

    def act(self, request: Request, payment: TaxPayment) -> Response:
        from .cancel import cancel

        body = TaxPaymentCancelSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        done = cancel(payment, request.user, body.validated_data.get("reason", ""))
        return Response(payment_detail(_payment(done.public_id), request.user))


class PaymentSendView(_PaymentAction):
    @requires_permission(PAYMENTS_INITIATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="taxpayments_payment_send",
        summary="Send an initiated tax payment again (same idempotency key)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.handle_action(request, public_id)

    def act(self, request: Request, payment: TaxPayment) -> Response:
        sent, send_error = _send(payment, request.user)
        return Response(
            {
                "send_error": send_error,
                "payment": payment_detail(_payment(sent.public_id), request.user),
            }
        )


class PaymentRetryView(_PaymentAction):
    @requires_permission(PAYMENTS_INITIATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="taxpayments_payment_retry",
        summary="A new attempt for a failed or cancelled tax payment",
        request=TaxPaymentRetrySerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.handle_action(request, public_id)

    def act(self, request: Request, payment: TaxPayment) -> Response:
        if payment.status not in (PaymentStatus.FAILED, PaymentStatus.CANCELLED):
            raise TaxPaymentError.on(
                "status",
                _("Only a failed or cancelled payment can be tried again."),
                "taxpayments.retry.status",
            )
        body = TaxPaymentRetrySerializer(data=request.data)
        body.is_valid(raise_exception=True)
        obligation = TaxObligation.objects.get(pk=payment.obligation_id)
        return pay(
            obligation,
            request.user,
            amount=None,
            source_account=payment.source_account,
            payment_date=None,
            scheduled_for=None,
            totp_code=body.validated_data.get("totp_code") or None,
        )


class PaymentBankFileView(_PaymentAction):
    @requires_permission(PAYMENTS_INITIATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="taxpayments_payment_bank_file",
        summary="Download the bill-payment file (the payment becomes submitted)",
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Any:
        return self.handle_action(request, public_id)

    def act(self, request: Request, payment: TaxPayment) -> Any:
        from .bank_file_route import download

        name, data = download(payment, request.user)
        response = HttpResponse(data, content_type="application/octet-stream")
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


class PaymentBankConfirmView(_PaymentAction):
    @requires_permission(PAYMENTS_INITIATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="taxpayments_payment_bank_confirm",
        summary="Confirm the bank processed the bill-payment file",
        request=TaxPaymentBankConfirmSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.handle_action(request, public_id)

    def act(self, request: Request, payment: TaxPayment) -> Response:
        from .bank_file_route import confirm_bank_processed

        body = TaxPaymentBankConfirmSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        done = confirm_bank_processed(payment, body.validated_data["bank_reference"], request.user)
        return Response(payment_detail(_payment(done.public_id), request.user))
