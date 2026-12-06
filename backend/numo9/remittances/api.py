"""Remittance endpoints (N-07-T12), under ``/api/v1/o/<org>/payroll/remittances/`` — feature
``payroll.core`` (read for GET, write for POST).

- ``GET remittances/`` — the screen's data: the remitter profile in force (RP account, type),
  the remittances (newest first; ``?status=open|due|overdue|paid``, ``?year=2026``) with their
  status, due date, amount, paid and balance, the **calendar** of remitting periods from the
  generator for ``?from=…&to=…`` (default: the 12 months around today) — periods without a
  remittance yet included —, the explicit **pay state** (``pay.available`` false with the reason
  "Pay from Numo9 — available in Tax payments", G-09) and what the person may do. Permission
  ``payroll.remittances.view``.
- ``GET remittances/<id>`` — the PD7A-style summary (``numo9.remittances.summary``), the payments,
  the bank accounts a payment may come from, the pay state. ``payroll.remittances.view``.
- ``POST remittances/<id>/payments`` ``{"reference", "paid_on", "bank_account", "amount"?,
  "idempotency_key"?, "override_reason"?}`` — record a payment made outside Numo9 (N-07-T10):
  201 with the summary and the payment; the same reference again answers 200 with
  ``created: false``; 400 with the ``remittances.payment.*`` code; the ledger's lock and
  negative-cash refusals as the ledger words them. ``payroll.remittances.pay``.
- ``GET remittances/profiles`` — the remitter profiles (history) and the RP accounts;
  ``POST remittances/profiles`` ``{"remitter_type", "effective_from", "registration"?, "amwa"?,
  "amwa_year"?, "note"?}`` — set or change the remitter type (``change_remitter_type``: the
  profile in force ends the day before). ``payroll.remittances.view`` / ``.manage``.

Another organisation's remittance is a 404.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.orgsettings.api import drf_errors
from numo9.orgsettings.locks import acting_user
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org

from .models import (
    PaymentMethod,
    Remittance,
    RemittancePayment,
    RemittanceRuleError,
    RemittanceStatus,
    RemitterProfile,
    RemitterType,
)
from .payments import record_payment
from .permissions import REMITTANCES_MANAGE, REMITTANCES_PAY, REMITTANCES_VIEW
from .profiles import change_remitter_type, live, profile_on
from .schedule import BusinessDays, periods
from .summary import money, pd7a

READ = "payroll.core.read"
WRITE = "payroll.core.write"
CALENDAR_MAX_DAYS = 800


def pay_state() -> dict[str, Any]:
    """Paying from Numo9 comes with tax payments (G-09, Phase 4): shown, disabled, explained."""
    return {
        "available": False,
        "available_after": "G-09",
        "reason": _("Pay from Numo9 — available in Tax payments."),
        "help": _(
            "Until then, pay in your bank or CRA My Business Account and record the payment here."
        ),
    }


def _today() -> dt.date:
    from numo9.contacts.models import organisation_today

    return organisation_today(current_org())


def _can(user: Any) -> dict[str, bool]:
    organisation = current_org()
    if organisation is None:  # pragma: no cover - the views run in an organisation
        return {"record_payment": False, "manage": False}
    return {
        "record_payment": bool(user and has_perm(user, organisation, REMITTANCES_PAY.key)),
        "manage": bool(user and has_perm(user, organisation, REMITTANCES_MANAGE.key)),
    }


def profile_row(profile: RemitterProfile | None) -> dict[str, Any] | None:
    if profile is None:
        return None
    return {
        "id": str(profile.public_id),
        "registration": {
            "id": str(profile.registration.public_id),
            "number": profile.registration.display_number,
        },
        "remitter_type": profile.remitter_type,
        "remitter_type_label": str(RemitterType(profile.remitter_type).label),
        "effective_from": profile.effective_from.isoformat(),
        "effective_to": profile.effective_to.isoformat() if profile.effective_to else None,
        "amwa": None if profile.amwa is None else money(profile.amwa),
        "amwa_year": profile.amwa_year,
        "note": profile.note,
    }


def row(remittance: Remittance) -> dict[str, Any]:
    return {
        "id": str(remittance.public_id),
        "agency": remittance.agency,
        "period_start": remittance.period_start.isoformat(),
        "period_end": remittance.period_end.isoformat(),
        "nominal_due_date": remittance.nominal_due_date.isoformat(),
        "due_date": remittance.due_date.isoformat(),
        "rolled": remittance.due_date != remittance.nominal_due_date,
        "holidays_checked": remittance.holidays_checked,
        "remitter_type": remittance.remitter_type,
        "status": remittance.status,
        "status_label": str(RemittanceStatus(remittance.status).label),
        "amount": money(remittance.amount),
        "paid_amount": money(remittance.paid_amount),
        "balance": money(remittance.balance),
        "recalculated_after_payment": remittance.recalculated_after_payment,
        "run_count": remittance.run_count,
    }


def payment_row(payment: RemittancePayment) -> dict[str, Any]:
    return {
        "id": str(payment.public_id),
        "method": payment.method,
        "method_label": str(PaymentMethod(payment.method).label),
        "confirmation": payment.confirmation,
        "amount": money(payment.amount),
        "paid_on": payment.paid_on.isoformat(),
        "bank_account": payment.bank_account.display_name,
        "journal": {
            "id": str(payment.journal.public_id),
            "number": payment.journal.number,
            "href": f"/o/{payment.organisation.public_id}/accounting/journals/"
            f"{payment.journal.public_id}",
        },
        "recorded_by": (
            str(getattr(payment.created_by, "name", "") or payment.created_by.email)
            if payment.created_by
            else None
        ),
    }


def _parse_day(value: str | None, field: str) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise serializers.ValidationError(
            {field: [_("Write the date as 2026-12-15.")]}, code="invalid"
        ) from None


def calendar(remitter_type: str, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
    existing = {
        r.period_start: r
        for r in Remittance.objects.filter(
            deleted_at__isnull=True, period_start__lte=end, period_end__gte=start
        )
    }
    out: list[dict[str, Any]] = []
    for period in periods(remitter_type, start, end, BusinessDays()):
        found = existing.get(period.start)
        out.append(
            {
                **period.as_dict(),
                "remittance": str(found.public_id) if found else None,
                "status": found.status if found else None,
                "amount": money(found.amount) if found else None,
            }
        )
    return out


def _remittance(public_id: Any) -> Remittance:
    found: Remittance | None = (
        Remittance.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("registration", "organisation")
        .first()
    )
    if found is None:
        raise NotFound(_("There's no remittance with this id in this organisation."))
    return found


def detail(remittance: Remittance, user: Any) -> dict[str, Any]:
    from numo9.banking.models import BankAccount

    payments = RemittancePayment.objects.filter(
        remittance=remittance, deleted_at__isnull=True
    ).select_related("journal", "bank_account", "created_by")
    banks = BankAccount.objects.filter(deleted_at__isnull=True).select_related("gl_account")
    return {
        **pd7a(remittance),
        "payments": [payment_row(p) for p in payments.order_by("paid_on", "id")],
        "bank_accounts": [
            {"id": str(b.public_id), "name": b.display_name, "code": b.gl_account.code}
            for b in banks.order_by("display_name")
        ],
        "pay": pay_state(),
        "can": _can(user),
    }


class RemittanceListView(APIView):
    queryset = Remittance._base_manager.none()

    @requires_permission(REMITTANCES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_remittances_list",
        summary="Remittances, the remitter profile, the calendar of periods and the pay state",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        today = _today()
        organisation = current_org()
        rows = Remittance.objects.filter(deleted_at__isnull=True).select_related("registration")
        wanted = request.query_params.get("status")
        if wanted:
            if wanted not in RemittanceStatus.values:
                raise serializers.ValidationError(
                    {"status": [_("Use open, due, overdue or paid.")]}
                )
            rows = rows.filter(status=wanted)
        year = request.query_params.get("year")
        if year:
            if not year.isdigit():
                raise serializers.ValidationError({"year": [_("Use a year like 2026.")]})
            rows = rows.filter(period_start__year=int(year))
        start = _parse_day(request.query_params.get("from"), "from") or today.replace(day=1)
        end = _parse_day(request.query_params.get("to"), "to") or (start + dt.timedelta(days=365))
        if end < start or (end - start).days > CALENDAR_MAX_DAYS:
            raise serializers.ValidationError(
                {"to": [_("Show at most two years, ending after the start.")]}
            )
        profile = profile_on(organisation, today)
        try:
            periods_shown = calendar(profile.remitter_type, start, end) if profile else []
        except RemittanceRuleError as error:
            raise drf_errors(error) from None
        user = acting_user()
        return Response(
            {
                "today": today.isoformat(),
                "profile": profile_row(profile),
                "remittances": [row(r) for r in rows.order_by("-period_start")],
                "calendar": periods_shown,
                "pay": pay_state(),
                "can": _can(user),
                "empty_message": (
                    "" if profile else _("Set your remitter type to see remittance due dates.")
                ),
            }
        )


class RemittanceDetailView(APIView):
    queryset = Remittance._base_manager.none()

    @requires_permission(REMITTANCES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_remittance_detail",
        summary="A remittance's PD7A-style summary, payments and pay state",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(detail(_remittance(public_id), acting_user()))


class PaymentSerializer(serializers.Serializer[Any]):
    reference = serializers.CharField(allow_blank=True, default="", max_length=100)
    paid_on = serializers.DateField(required=False, allow_null=True, default=None)
    bank_account = serializers.UUIDField()
    amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, required=False, allow_null=True, default=None
    )
    idempotency_key = serializers.CharField(allow_blank=True, default="", max_length=120)
    override_reason = serializers.CharField(allow_blank=True, default="", max_length=500)


class RemittancePaymentView(APIView):
    queryset = Remittance._base_manager.none()

    @requires_permission(REMITTANCES_PAY.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_remittance_record_payment",
        summary="Record a remittance payment made outside Numo9 (posts the payment journal once)",
        request=PaymentSerializer,
        responses={200: OpenApiTypes.OBJECT, 201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.banking.models import BankAccount

        remittance = _remittance(public_id)  # another organisation's: 404 before anything
        payload = PaymentSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        bank = BankAccount.objects.filter(
            public_id=data["bank_account"], deleted_at__isnull=True
        ).first()
        user = acting_user()
        try:
            result = record_payment(
                remittance,
                reference=data["reference"],
                paid_on=data["paid_on"],
                bank_account=bank,
                user=user,
                amount=None if data["amount"] is None else Decimal(data["amount"]),
                idempotency_key=data["idempotency_key"]
                or request.headers.get("Idempotency-Key", ""),
                override_reason=data["override_reason"],
            )
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        remittance.refresh_from_db()
        return Response(
            {
                **detail(remittance, user),
                "payment": payment_row(result.payment),
                "created": result.created,
            },
            status=status.HTTP_201_CREATED if result.created else status.HTTP_200_OK,
        )


class ProfileSerializer(serializers.Serializer[Any]):
    remitter_type = serializers.ChoiceField(choices=RemitterType.choices)
    effective_from = serializers.DateField()
    registration = serializers.UUIDField(required=False, allow_null=True, default=None)
    amwa = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, allow_null=True, default=None
    )
    amwa_year = serializers.IntegerField(required=False, allow_null=True, default=None)
    note = serializers.CharField(allow_blank=True, default="", max_length=500)


def _profiles_body() -> dict[str, Any]:
    from numo9.orgsettings.models import RegistrationType, TaxRegistration

    organisation = current_org()
    accounts = TaxRegistration.objects.filter(
        type=RegistrationType.RP, deleted_at__isnull=True
    ).order_by("number")
    return {
        "current": profile_row(profile_on(organisation, _today())),
        "profiles": [profile_row(p) for p in live(organisation)],
        "rp_accounts": [{"id": str(a.public_id), "number": a.display_number} for a in accounts],
        "remitter_types": [{"value": v, "label": str(label)} for v, label in RemitterType.choices],
    }


class RemitterProfileView(APIView):
    queryset = RemitterProfile._base_manager.none()

    @requires_permission(REMITTANCES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_remitter_profiles",
        summary="Remitter profiles (history) and the RP accounts",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(_profiles_body())

    @requires_permission(REMITTANCES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_remitter_profile_change",
        summary="Set or change the remitter type (the profile in force ends the day before)",
        request=ProfileSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.orgsettings.models import TaxRegistration

        payload = ProfileSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        registration = None
        if data["registration"] is not None:
            registration = TaxRegistration.objects.filter(
                public_id=data["registration"], deleted_at__isnull=True
            ).first()
            if registration is None:
                raise serializers.ValidationError(
                    {"registration": [_("There's no such RP account in this organisation.")]}
                )
        try:
            change_remitter_type(
                current_org(),
                remitter_type=data["remitter_type"],
                effective_from=data["effective_from"],
                registration=registration,
                amwa=data["amwa"],
                amwa_year=data["amwa_year"],
                note=data["note"],
                user=acting_user(),
            )
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(_profiles_body(), status=status.HTTP_201_CREATED)
