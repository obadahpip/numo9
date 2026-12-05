"""Pay schedules API (N-02-T13), under ``/api/v1/o/<org>/payroll/``.

- ``schedules`` — ``GET`` the live schedules (``archived=true`` for archived ones), each with its
  employee count and its next pay dates; ``POST`` one (name, frequency, anchor date, pay-date
  offset, holiday rule and jurisdiction — ``periods_per_year`` is derived, never typed);
- ``schedules/preview`` — ``POST`` the same fields, nothing saved: the next pay dates and whether
  this year or next has a 27th (53rd) pay date — the settings form's live preview (N-02-T14);
- ``schedules/<id>`` — ``GET``; ``PATCH`` (frequency and anchor can't change once regular runs
  use the schedule: ``payroll.schedule.has_runs`` — add a new schedule instead); ``DELETE``
  archives (soft delete; its runs keep it);
- ``schedules/<id>/periods`` — ``GET`` ``?year=2026`` the periods paid in a year (numbered, the
  extra one flagged) or ``?from=2026-12-01&count=6`` the next ones (``numo9.payroll.periods``).

Permissions ``payroll.runs.view`` (read) / ``payroll.schedules.manage`` (write); feature keys
``payroll.core.read`` / ``.write`` (402 without Payroll). Another organisation's schedule is a 404.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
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
from numo9.contacts.api import drf_errors
from numo9.orgsettings.validators import Province
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import periods
from .models import (
    HolidayRule,
    PayFrequency,
    PayRun,
    PayRunStatus,
    PayRunType,
    PaySchedule,
    WorkerPay,
)
from .permissions import RUNS_VIEW, SCHEDULES_MANAGE

READ = "payroll.core.read"
WRITE = "payroll.core.write"
PREVIEW_COUNT = 6
MAX_COUNT = 60
#: Fields that move every period: frozen once regular runs use the schedule.
PERIOD_FIELDS = ("frequency", "anchor_date")


def today() -> dt.date:
    return timezone.localdate()


def _schedule(public_id: Any) -> PaySchedule:
    found: PaySchedule | None = PaySchedule.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound(_("There's no pay schedule with this id in this organisation."))
    return found


def _employees(schedule: PaySchedule, day: dt.date) -> int:
    return (
        WorkerPay.objects.filter(
            schedule=schedule, deleted_at__isnull=True, effective_from__lte=day
        )
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=day))
        .values("worker_id")
        .distinct()
        .count()
    )


def _extra_years(schedule: PaySchedule, day: dt.date) -> list[int]:
    return [
        year for year in (day.year, day.year + 1) if periods.year_has_extra_period(schedule, year)
    ]


def schedule_json(schedule: PaySchedule, *, preview: bool = True) -> dict[str, Any]:
    day = today()
    body: dict[str, Any] = {
        "id": str(schedule.public_id) if schedule.pk else None,
        "name": schedule.name,
        "frequency": schedule.frequency,
        "frequency_label": str(PayFrequency(schedule.frequency).label),
        "periods_per_year": schedule.periods_per_year,
        "anchor_date": schedule.anchor_date.isoformat(),
        "pay_date_offset_days": schedule.pay_date_offset_days,
        "holiday_rule": schedule.holiday_rule,
        "holiday_jurisdiction": schedule.holiday_jurisdiction,
        "jurisdiction_used": periods.jurisdiction_of(schedule),
        "active": schedule.active,
        "archived": schedule.deleted_at is not None,
    }
    if schedule.pk:
        body["employees"] = _employees(schedule, day)
        body["has_runs"] = _has_runs(schedule)
    if preview:
        body["upcoming"] = [p.as_dict() for p in periods.upcoming(schedule, day, PREVIEW_COUNT)]
        body["extra_period_years"] = _extra_years(schedule, day)
    return body


def _has_runs(schedule: PaySchedule) -> bool:
    return (
        PayRun.objects.filter(schedule=schedule, run_type=PayRunType.REGULAR)
        .exclude(status=PayRunStatus.VOIDED)
        .exists()
    )


class ScheduleInput(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=100)
    frequency = serializers.ChoiceField(choices=PayFrequency.choices)
    anchor_date = serializers.DateField()
    pay_date_offset_days = serializers.IntegerField(default=0)
    holiday_rule = serializers.ChoiceField(
        choices=HolidayRule.choices, default=HolidayRule.PREVIOUS_BUSINESS_DAY
    )
    holiday_jurisdiction = serializers.ChoiceField(
        choices=Province.choices, allow_blank=True, default=""
    )
    active = serializers.BooleanField(default=True)


def _save(schedule: PaySchedule) -> PaySchedule:
    try:
        schedule.full_clean(exclude=["periods_per_year"])
    except DjangoValidationError as error:
        raise drf_errors(error) from error
    schedule.save()
    return schedule


class ScheduleListView(APIView):
    queryset = PaySchedule._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_schedules_list",
        summary="Pay schedules with their next pay dates",
        parameters=[OpenApiParameter("archived", bool, description="Archived schedules")],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        archived = request.query_params.get("archived") == "true"
        rows = PaySchedule.objects.filter(deleted_at__isnull=not archived).order_by("name", "id")
        return Response({"results": [schedule_json(s) for s in rows]})

    @requires_permission(SCHEDULES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_schedules_create",
        summary="Add a pay schedule",
        request=ScheduleInput,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        payload = ScheduleInput(data=request.data)
        payload.is_valid(raise_exception=True)
        with transaction.atomic():
            schedule = _save(PaySchedule(organisation=current_org(), **payload.validated_data))
        return Response(schedule_json(schedule), status=status.HTTP_201_CREATED)


class SchedulePreviewView(APIView):
    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_schedules_preview",
        summary="The next pay dates of schedule settings, without saving them",
        request=ScheduleInput,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = dict(request.data)
        data.setdefault("name", "Preview")
        payload = ScheduleInput(data=data)
        payload.is_valid(raise_exception=True)
        schedule = PaySchedule(organisation=current_org(), **payload.validated_data)
        try:
            schedule.clean_fields(exclude=["periods_per_year", "name"])
            schedule.clean()
        except DjangoValidationError as error:
            if not (hasattr(error, "error_dict") and set(error.error_dict) <= {"name"}):
                raise drf_errors(error) from error
        return Response(schedule_json(schedule))


class ScheduleDetailView(APIView):
    queryset = PaySchedule._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="payroll_schedule_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(schedule_json(_schedule(public_id)))

    @requires_permission(SCHEDULES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_schedule_update",
        summary="Change a pay schedule",
        request=ScheduleInput(partial=True),
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        schedule = _schedule(public_id)
        payload = ScheduleInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        moved = [f for f in PERIOD_FIELDS if f in data and data[f] != getattr(schedule, f)]
        if moved and _has_runs(schedule):
            raise ValidationError(
                {
                    moved[0]: [
                        serializers.ErrorDetail(
                            _(
                                "Pay runs already use this schedule's periods, so its frequency "
                                "and first period can't change. Add a new schedule instead."
                            ),
                            code="payroll.schedule.has_runs",
                        )
                    ]
                }
            )
        for name, value in data.items():
            setattr(schedule, name, value)
        with transaction.atomic():
            _save(schedule)
        return Response(schedule_json(schedule))

    @requires_permission(SCHEDULES_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="payroll_schedule_archive", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        _schedule(public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class SchedulePeriodsView(APIView):
    queryset = PaySchedule._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_schedule_periods",
        summary="A schedule's periods: those paid in a year, or the next ones",
        parameters=[
            OpenApiParameter("year", int),
            OpenApiParameter("from", OpenApiTypes.DATE),
            OpenApiParameter("count", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        schedule = _schedule(public_id)
        params = request.query_params
        try:
            if params.get("year"):
                year = int(params["year"])
                if not 2000 <= year <= 2100:
                    raise ValueError
                found = periods.periods_paid_in(schedule, year)
                return Response(
                    {
                        "year": year,
                        "pay_dates": len(found),
                        "extra": len(found) > schedule.periods_per_year,
                        "results": [p.as_dict() for p in found],
                    }
                )
            start = dt.date.fromisoformat(params["from"]) if params.get("from") else today()
            count = int(params.get("count") or PREVIEW_COUNT)
        except ValueError as error:
            raise ValidationError(
                {"non_field_errors": [_("Use year=2026, or from=2026-12-01 and count=6.")]}
            ) from error
        count = max(1, min(count, MAX_COUNT))
        return Response(
            {"results": [p.as_dict() for p in periods.upcoming(schedule, start, count)]}
        )
