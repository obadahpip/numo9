"""Amortisation schedule API (FN-02-T14), under ``/api/v1/o/<org>/finance/loans/<id>/``.

- ``GET …/schedule`` — the loan's schedule: the active version (created as version 1 the first time
  an active loan's schedule is asked for), ``?version=<n>`` an older one; a draft's live preview
  (``version: null``, nothing saved); a revolving line of credit's statement lines from its draws
  and repayments (``kind: revolving``). With the summary tiles (payment, total interest, YTD
  interest calendar and fiscal, payoff date, interest remaining — ``?as_of=`` defaults to today)
  and per line its status (scheduled / posted / skipped), posted journal, extra payment and
  negative-amortisation flag.
- ``GET …/schedule/versions`` — every version, newest first, with its reason, who and when, the
  event that made it and the totals delta against the version before.
- ``POST …/recalculate/preview`` — what an event (rate change, extra payment, payment holiday,
  restructure) would change: the before/after diff (changed lines, totals delta); nothing saved.
- ``POST …/recalculate`` — apply it: a new version (``finance.loans.manage``).
- ``GET …/what-if?extra=<amount>&as_of=<date>`` — the schedule with ``extra`` paid with every
  remaining payment (EXTRA X7): interest saved, new payoff date, and ``start`` — the state the
  browser's TypeScript engine projects from for the instant slider preview. Nothing saved.
- ``GET …/schedule/export?export=pdf|xlsx`` — the schedule as a Letter PDF (organisation name
  header) or a spreadsheet (``export``, not ``format``: that is DRF's renderer switch).

Features ``finance.loans.read`` / ``.write``; permissions ``finance.loans.view`` (reading, previews,
what-if, export) and ``finance.loans.manage`` (``recalculate``). Refusals: 409 ``{code, detail}``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import org_context

from . import schedules
from .api import READ, WRITE, RateField, _entry, _one, conflict
from .models import (
    Loan,
    LoanEvent,
    LoanFee,
    LoanRateChange,
    LoanScheduleEvent,
    LoanScheduleLine,
    LoanScheduleVersion,
    PaymentType,
    ScheduleEventKind,
)
from .permissions import LOANS_MANAGE, LOANS_VIEW
from .schedule import (
    BalanceEvent,
    Continuation,
    Event,
    ExtraPayment,
    LineStatus,
    PaymentHoliday,
    RateChange,
    RateStep,
    Restructure,
    ScheduleDiff,
    ScheduleLine,
    ScheduleSummary,
    Totals,
    loc_schedule,
    payment_dates,
    summarise,
)
from .schedule import (
    PaymentType as EnginePaymentType,
)

HUNDRED = Decimal(100)
EXPORT_FORMATS = ("pdf", "xlsx")
#: Longest line-of-credit statement history shown (50 years of monthly statements).
MAX_STATEMENTS = 600


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def _date(params: Any, name: str) -> dt.date | None:
    text = params.get(name)
    if not text:
        return None
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise ValidationError({name: [_("Enter a date as YYYY-MM-DD.")]}) from None


# ---- output shapes ------------------------------------------------------------------------------


def line_json(line: ScheduleLine, row: LoanScheduleLine | None = None) -> dict[str, Any]:
    return {
        "n": line.n,
        "due": line.due,
        "date": line.date,
        "opening": _money(line.opening),
        "payment": _money(line.payment),
        "extra": _money(line.extra),
        "interest": _money(line.interest),
        "principal": _money(line.principal),
        "closing": _money(line.closing),
        "cumulative_interest": _money(line.cumulative_interest),
        "status": line.status.value,
        "negative_amortisation": line.negative_amortisation,
        "posted_journal": _entry(row.posted_journal) if row is not None else None,
        "draws": _money(getattr(line, "draws", None)),
        "repayments": _money(getattr(line, "repayments", None)),
    }


def totals_json(totals: Totals) -> dict[str, Any]:
    return {
        "count": totals.count,
        "total_interest": _money(totals.total_interest),
        "total_paid": _money(totals.total_paid),
        "final_payment": _money(totals.final_payment),
        "payoff_date": totals.payoff_date,
    }


def diff_json(result: ScheduleDiff) -> dict[str, Any]:
    return {
        "changes": [
            {
                "n": change.n,
                "kind": change.kind.value,
                "fields": list(change.fields),
                "before": line_json(change.before) if change.before else None,
                "after": line_json(change.after) if change.after else None,
            }
            for change in result.changes
        ],
        "first_changed": result.first_changed,
        "before": totals_json(result.before),
        "after": totals_json(result.after),
        "delta": {
            "count": result.delta.count,
            "total_interest": _money(result.delta.total_interest),
            "total_paid": _money(result.delta.total_paid),
            "payoff_days": result.delta.payoff_days,
        },
        "interest_saved": _money(result.interest_saved),
    }


def summary_json(summary: ScheduleSummary) -> dict[str, Any]:
    return {
        "as_of": summary.as_of,
        "payment": _money(summary.payment),
        "count": summary.count,
        "final_payment": _money(summary.final_payment),
        "payoff_date": summary.payoff_date,
        "total_interest": _money(summary.total_interest),
        "total_principal": _money(summary.total_principal),
        "total_paid": _money(summary.total_paid),
        "total_cost": _money(summary.total_cost),
        "fiscal_year_start": summary.fiscal_year_start,
        "interest_ytd_calendar": _money(summary.interest_ytd_calendar),
        "interest_ytd_fiscal": _money(summary.interest_ytd_fiscal),
        "interest_remaining": _money(summary.interest_remaining),
        "remaining_payments": summary.remaining_payments,
        "balance": _money(summary.balance),
        "next_payment_date": summary.next_payment_date,
        "next_payment": _money(summary.next_payment),
    }


def continuation_json(start: Continuation) -> dict[str, Any]:
    """The state the browser's engine projects the what-if slider from (camelCase like the
    TypeScript ``Continuation``; amounts and the rate as exact decimal strings)."""
    return {
        "n": start.n,
        "balance": str(start.balance),
        "cumulativeInterest": str(start.cumulative_interest),
        "periodicRate": str(start.periodic_rate),
        "regular": str(start.regular),
        "paymentType": start.payment_type.value,
        "payments": start.payments,
        "dates": [
            {"n": d.n, "due": d.due.isoformat(), "date": d.date.isoformat()} for d in start.dates
        ],
        "exact": start.exact,
    }


def _version_json(version: LoanScheduleVersion) -> dict[str, Any]:
    by = version.created_by
    return {
        "version": version.version,
        "reason": version.reason,
        "active": version.active,
        "created_at": version.created_at,
        "created_by": getattr(by, "name", None) or getattr(by, "email", None),
    }


def _event_json(event: LoanScheduleEvent | None) -> dict[str, Any] | None:
    if event is None:
        return None
    return {
        "kind": event.kind,
        "date": event.date,
        "from_n": event.from_n,
        "amount": _money(event.amount),
        "recurring": event.recurring,
        "until": event.until,
        "payments": event.payments,
        "new_rate": None if event.new_rate is None else f"{event.new_rate:.4f}",
        "payment_type": event.payment_type or None,
        "payment_amount": _money(event.payment_amount),
    }


# ---- the schedule ------------------------------------------------------------------------------


def _fiscal_year_end(loan: Loan) -> tuple[int, int]:
    from numo9.orgsettings.service import get_settings

    settings = get_settings(loan.organisation)
    return settings.fye_month, settings.fye_day


def _expensed_fees(loan: Loan) -> Decimal:
    with org_context(loan.organisation):
        fees = LoanFee.objects.filter(loan=loan, deleted_at__isnull=True, treatment="expense")
        return sum((fee.amount for fee in fees), Decimal("0.00"))


def _regular(lines: list[ScheduleLine], as_of: dt.date) -> Decimal | None:
    """The regular payment now: the next payment (without its extra) unless it is the final
    one, else the first payment of the schedule."""
    upcoming = [ln for ln in lines if ln.date > as_of and ln.status is not LineStatus.SKIPPED]
    if len(upcoming) > 1:
        return upcoming[0].payment - upcoming[0].extra
    return lines[0].payment - lines[0].extra if lines else None


def revolving_lines(loan: Loan, as_of: dt.date) -> list[ScheduleLine]:
    """A line of credit's statement lines (FN-02-T08) from its draws and repayments, monthly (or
    by its payment frequency) from the first payment date, through the statement after
    ``as_of`` and the last event."""
    with org_context(loan.organisation):
        events = list(LoanEvent.objects.filter(loan=loan, deleted_at__isnull=True))
        changes = list(LoanRateChange.objects.filter(loan=loan, deleted_at__isnull=True))
    if not events:
        return []
    first_event = min(e.date for e in events)
    opening = min(d for d in (loan.disbursement_date, first_event) if d is not None)
    first = loan.first_payment_date or _month_end(opening)
    first = max(first, opening)
    last_needed = max(as_of, max(e.date for e in events))
    dates: list[dt.date] = []
    for when in payment_dates(first, loan.payment_frequency, MAX_STATEMENTS):
        dates.append(when.due)
        if when.due >= last_needed:
            break
    schedule = loc_schedule(
        opening,
        dates,
        [BalanceEvent(e.date, e.signed_amount) for e in events],
        loan.annual_rate_fraction,
        rate_changes=[RateStep(c.effective_date, c.new_rate / HUNDRED) for c in changes],
    )
    return list(schedule.lines)


def _month_end(day: dt.date) -> dt.date:
    following = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return following - dt.timedelta(days=1)


def schedule_payload(
    loan: Loan, as_of: dt.date, number: int | None = None, user: Any = None
) -> dict[str, Any]:
    """The schedule screen's data (module docstring)."""
    fiscal = _fiscal_year_end(loan)
    fees = _expensed_fees(loan)
    base: dict[str, Any] = {
        "loan": {"id": str(loan.public_id), "label": loan.label, "status": loan.status},
        "currency": loan.currency,
        "nominal_annual_rate": f"{loan.nominal_annual_rate:.4f}",
    }
    if loan.is_revolving:
        lines = revolving_lines(loan, as_of)
        summary = summarise(lines, as_of=as_of, fiscal_year_end=fiscal, fees=fees)
        return {
            **base,
            "kind": "revolving",
            "version": None,
            "versions": 0,
            "summary": summary_json(summary),
            "lines": [line_json(line) for line in lines],
            "negative_amortisation": False,
        }
    rows: list[LoanScheduleLine] = []
    if loan.is_draft and number is None:
        version = None
        lines = list(schedules.projected(loan).lines)
    else:
        if number is None:
            version = schedules.ensure_schedule(loan, user)
        else:
            with org_context(loan.organisation):
                version = LoanScheduleVersion.objects.filter(loan=loan, version=number).first()
            if version is None:
                raise NotFound
        with org_context(loan.organisation):
            rows = list(
                LoanScheduleLine.objects.filter(organisation=loan.organisation, version=version)
                .select_related("posted_journal")
                .order_by("n")
            )
        lines = [schedules.engine_line(row) for row in rows]
    summary = summarise(
        lines, as_of=as_of, payment=_regular(lines, as_of), fiscal_year_end=fiscal, fees=fees
    )
    with org_context(loan.organisation):
        count = LoanScheduleVersion.objects.filter(loan=loan).count()
    return {
        **base,
        "kind": "periodic",
        "version": _version_json(version) if version is not None else None,
        "versions": count,
        "summary": summary_json(summary),
        "lines": [line_json(line, rows[i] if rows else None) for i, line in enumerate(lines)],
        "negative_amortisation": any(line.negative_amortisation for line in lines),
    }


# ---- recalculation input ------------------------------------------------------------------------


class RecalculationSerializer(serializers.Serializer[Any]):
    kind = serializers.ChoiceField(choices=ScheduleEventKind.choices)
    date = serializers.DateField()
    new_rate = RateField(required=False, allow_null=True)
    amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, required=False, allow_null=True
    )
    recurring = serializers.BooleanField(required=False, default=False)
    until = serializers.DateField(required=False, allow_null=True)
    payments = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    payment_type = serializers.ChoiceField(
        choices=PaymentType.choices, required=False, allow_blank=True, allow_null=True
    )
    payment_amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, required=False, allow_null=True
    )
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=500)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        kind = attrs["kind"]
        if kind == ScheduleEventKind.RATE_CHANGE and attrs.get("new_rate") is None:
            raise ValidationError({"new_rate": [_("Enter the new annual rate.")]})
        if kind == ScheduleEventKind.EXTRA_PAYMENT:
            amount = attrs.get("amount")
            if amount is None or amount <= 0:
                raise ValidationError({"amount": [_("Enter an extra amount above zero.")]})
            if attrs.get("until") and attrs["until"] < attrs["date"]:
                raise ValidationError(
                    {"until": [_("The last extra payment can't be before the first.")]}
                )
        if kind == ScheduleEventKind.RESTRUCTURE and not any(
            attrs.get(name) not in (None, "")
            for name in ("new_rate", "payments", "payment_type", "payment_amount")
        ):
            raise ValidationError(
                {
                    "kind": [
                        _(
                            "Say what the restructure changes: the rate, the number of payments "
                            "left, the payment type or the payment."
                        )
                    ]
                }
            )
        if attrs.get("payment_type") == PaymentType.CUSTOM and not attrs.get("payment_amount"):
            raise ValidationError({"payment_amount": [_("Enter the lender's payment.")]})
        if attrs.get("new_rate") is not None and not 0 <= attrs["new_rate"] <= 100:
            raise ValidationError({"new_rate": [_("Enter a rate from 0 % to 100 %.")]})
        return attrs


def event_of(data: dict[str, Any]) -> Event:
    kind = data["kind"]
    day = data["date"]
    rate = data.get("new_rate")
    fraction = None if rate is None else rate / HUNDRED
    if kind == ScheduleEventKind.RATE_CHANGE:
        if fraction is None:  # the serializer refuses this
            raise ValidationError({"new_rate": [_("Enter the new annual rate.")]})
        return RateChange(day, fraction)
    if kind == ScheduleEventKind.EXTRA_PAYMENT:
        return ExtraPayment(
            day, data["amount"], recurring=data.get("recurring", False), until=data.get("until")
        )
    if kind == ScheduleEventKind.PAYMENT_HOLIDAY:
        return PaymentHoliday(day, data.get("payments") or 1)
    payment_type = data.get("payment_type") or None
    return Restructure(
        day,
        nominal_rate=fraction,
        remaining_payments=data.get("payments"),
        payment_type=EnginePaymentType(payment_type) if payment_type else None,
        payment_amount=data.get("payment_amount"),
    )


def recalculation_json(result: schedules.Recalculation) -> dict[str, Any]:
    return {
        "kept": result.kept,
        "from_n": result.event.from_n,
        "diff": diff_json(result.diff),
        "lines": [line_json(line) for line in result.after.lines],
        "version": _version_json(result.version) if result.version is not None else None,
    }


# ---- views --------------------------------------------------------------------------------------

AS_OF = OpenApiParameter("as_of", OpenApiTypes.DATE, description="Summary date (default: today)")


class LoanScheduleView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_schedule",
        summary="The loan's amortisation schedule and summary",
        parameters=[
            AS_OF,
            OpenApiParameter("version", OpenApiTypes.INT, description="An older version"),
        ],
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        as_of = _date(request.query_params, "as_of") or timezone.localdate()
        number = request.query_params.get("version")
        if number is not None and not str(number).isdigit():
            raise ValidationError({"version": [_("Enter a version number.")]})
        try:
            return Response(
                schedule_payload(loan, as_of, int(number) if number else None, request.user)
            )
        except schedules.NotPeriodic as error:
            return conflict(error)


class LoanScheduleVersionsView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_schedule_versions",
        summary="The loan's schedule versions, newest first, with what changed",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        with org_context(loan.organisation):
            versions = list(
                LoanScheduleVersion.objects.filter(loan=loan)
                .select_related("created_by")
                .order_by("version")
            )
            events = {e.version_id: e for e in LoanScheduleEvent.objects.filter(loan=loan)}
        results: list[dict[str, Any]] = []
        previous: LoanScheduleVersion | None = None
        for version in versions:
            row = _version_json(version)
            row["event"] = _event_json(events.get(version.pk))
            lines = [schedules.engine_line(r) for r in schedules.stored_rows(version)]
            row["totals"] = totals_json(Totals.of(lines))
            if previous is not None:
                change = schedules.version_diff(previous, version)
                row["delta"] = diff_json(change)["delta"]
                row["changed_lines"] = len(change.changes)
            else:
                row["delta"], row["changed_lines"] = None, 0
            results.append(row)
            previous = version
        return Response({"results": list(reversed(results))})


class _RecalculateBase(APIView):
    queryset = Loan._base_manager.none()

    def _event(self, request: Request) -> tuple[Event, str]:
        incoming = RecalculationSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        return event_of(incoming.validated_data), incoming.validated_data["reason"]


class LoanRecalculatePreviewView(_RecalculateBase):
    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_recalculate_preview",
        summary="Preview a rate change, extra payment, payment holiday or restructure: the "
        "before/after diff (nothing is saved)",
        request=RecalculationSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        event, _reason = self._event(request)
        try:
            return Response(recalculation_json(schedules.preview(loan, event)))
        except (schedules.NotPeriodic, schedules.RecalculationRefused) as error:
            return conflict(error)


class LoanRecalculateView(_RecalculateBase):
    @requires_permission(LOANS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_loans_recalculate",
        summary="Apply a rate change, extra payment, payment holiday or restructure: a new "
        "schedule version (posted lines are kept unchanged)",
        request=RecalculationSerializer,
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        event, reason = self._event(request)
        try:
            result = schedules.commit(loan, event, reason, request.user)
        except (schedules.NotPeriodic, schedules.RecalculationRefused) as error:
            return conflict(error)
        return Response(recalculation_json(result), status=status.HTTP_201_CREATED)


class LoanWhatIfView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_what_if",
        summary="What paying an extra amount with every remaining payment would do (nothing is "
        "saved)",
        parameters=[
            OpenApiParameter("extra", OpenApiTypes.STR, description="Extra per payment"),
            AS_OF,
        ],
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        loan = _one(public_id)
        text = str(request.query_params.get("extra") or "0").replace(",", "").replace("$", "")
        try:
            extra = Decimal(text).quantize(Decimal("0.01"))
        except ArithmeticError:
            raise ValidationError({"extra": [_("Enter an amount, for example 100.")]}) from None
        if not extra.is_finite() or extra < 0 or extra > Decimal("100000000"):
            raise ValidationError({"extra": [_("Enter an amount of zero or more.")]})
        as_of = _date(request.query_params, "as_of")
        try:
            result = schedules.what_if(loan, extra, as_of)
        except (schedules.NotPeriodic, schedules.RecalculationRefused) as error:
            return conflict(error)
        change = result.diff
        return Response(
            {
                "extra": _money(extra),
                "kept": result.kept,
                "interest_saved": _money(result.interest_saved),
                "payments_saved": result.payments_saved,
                "payoff_date": change.after.payoff_date,
                "payoff_date_before": change.before.payoff_date,
                "total_interest": _money(change.after.total_interest),
                "total_interest_before": _money(change.before.total_interest),
                "start": continuation_json(result.start),
                "lines": [line_json(line) for line in result.projection.lines[result.kept :]],
            }
        )


class LoanScheduleExportView(APIView):
    queryset = Loan._base_manager.none()

    @requires_permission(LOANS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_loans_schedule_export",
        summary="The schedule as PDF (Letter) or XLSX",
        parameters=[
            OpenApiParameter("export", OpenApiTypes.STR, enum=list(EXPORT_FORMATS)),
            AS_OF,
            OpenApiParameter("version", OpenApiTypes.INT),
        ],
        responses={200: OpenApiTypes.BINARY, 409: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        from .schedule_export import export

        loan = _one(public_id)
        fmt = request.query_params.get("export", "pdf")
        if fmt not in EXPORT_FORMATS:
            raise ValidationError({"export": [_("Use pdf or xlsx.")]})
        as_of = _date(request.query_params, "as_of") or timezone.localdate()
        number = request.query_params.get("version")
        if number is not None and not str(number).isdigit():
            raise ValidationError({"version": [_("Enter a version number.")]})
        try:
            payload = schedule_payload(loan, as_of, int(number) if number else None, request.user)
        except schedules.NotPeriodic as error:
            return conflict(error)
        locale = (getattr(request, "LANGUAGE_CODE", None) or "en-ca").lower()
        body, content_type, name = export(loan, payload, fmt, locale)
        response = HttpResponse(body, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response
