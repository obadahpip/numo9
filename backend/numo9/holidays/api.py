"""Statutory holiday APIs (N-13-T10), under ``/api/v1/o/<org>/payroll/``.

- ``holidays?jurisdiction=&year=`` — ``GET`` one jurisdiction's calendar for a year as the
  organisation sees it (the platform calendar with its own holidays added and hidden days left
  out; ``jurisdiction`` defaults to the organisation's province, else ON; ``year`` to this year):
  the calendar's source and client confirmation, each holiday with its day off and origin, the
  organisation's changes (added and hidden days, with their reasons). A year without a calendar
  answers ``calendar: null`` with ``missing`` = the ``holidays.calendar_missing`` message — never an
  empty list that would read as "no holidays";
- ``holidays/changes`` — ``POST`` an organisation holiday (``action: add`` — name, date, day off)
  or hide a platform holiday (``action: hide`` — date); a reason is required (400 with the field);
  ``holidays/changes/<id>`` — ``GET``; ``PATCH`` an added holiday (name, French name, date, day
  off, reason; a hidden day can only be removed); ``DELETE`` removes the change (soft delete,
  audited): the platform holiday shows again / the added one goes;
- ``holidays/stat-pay-rules?jurisdiction=&on=`` — ``GET`` the stat-pay rules in force on ``on``
  (today by default), every parameter, the source and the client confirmation (read only:
  platform data);
- ``runs/<id>/stat-holidays?as_of=`` — ``GET`` the run's "Statutory holidays in this period" panel
  (``numo9.holidays.payrun.stat_holiday_panel``) with ``editable``;
- ``runs/<id>/stat-holidays/attendance`` — ``PUT`` one employee and one holiday of the panel:
  ``hours_worked`` on the holiday, ``substitute_day`` (only where the rule allows it), the
  ``absent_days`` without reason, ``note``; the run must be draft or calculated (409
  ``payroll.run.not_editable``), a calculated run becomes stale (recalculate to update the lines);
  the worker must be in the run and the day a holiday day off of their province in the period
  (400 ``holidays.attendance.*``). Answers the panel.

Feature keys ``payroll.core.read`` (``GET``) / ``payroll.core.write``; permissions
``payroll.holidays.view`` / ``payroll.holidays.manage`` (calendar and rules),
``payroll.runs.view`` / ``payroll.runs.prepare`` (run panel). Another organisation's record is
a 404.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, cast

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.payroll.jurisdictions import Jurisdiction
from numo9.payroll.models import PayRun
from numo9.payroll.permissions import RUNS_PREPARE, RUNS_VIEW
from numo9.payroll.runs import PayRunRefused, assert_editable, locked, mark_edited
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .models import (
    HolidayAttendance,
    HolidayError,
    OrgHolidayAction,
    OrgStatHoliday,
    StatHolidayCalendar,
    StatPayRule,
)
from .permissions import HOLIDAYS_MANAGE, HOLIDAYS_VIEW
from .services import HolidayCalendarMissing, holidays_in_year

READ = "payroll.core.read"
WRITE = "payroll.core.write"
DEFAULT_JURISDICTION = "ON"


def _language() -> str:
    return get_language() or "en"


def _save(row: Any) -> None:
    try:
        with transaction.atomic():
            row.full_clean(exclude=["organisation"])
            row.save()
    except DjangoValidationError as error:
        raise drf_errors(error) from error


def _bad(field: str, message: str, code: str) -> serializers.ValidationError:
    return drf_errors(DjangoValidationError({field: DjangoValidationError(message, code=code)}))


def _valid(serializer: type[serializers.Serializer[Any]], data: Any) -> dict[str, Any]:
    incoming = serializer(data=data, partial=True)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def default_jurisdiction() -> str:
    """The organisation's province (physical, else mailing address), else Ontario."""
    from numo9.orgsettings.models import OrganisationSettings

    row = OrganisationSettings.objects.filter(organisation=current_org()).first()
    for value in (getattr(row, "physical_province", ""), getattr(row, "mailing_province", "")):
        if value and value.upper() in Jurisdiction.values:
            return str(value).upper()
    return DEFAULT_JURISDICTION


def _jurisdiction(request: Request) -> str:
    value = (request.query_params.get("jurisdiction") or "").upper() or default_jurisdiction()
    if value not in Jurisdiction.values:
        raise _bad(
            "jurisdiction", _("Choose a province, a territory or Federal."), "holidays.jurisdiction"
        )
    return value


def _date(request: Request, name: str) -> dt.date | None:
    raw = request.query_params.get(name)
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as error:
        raise _bad(name, _("Use a date like 2026-09-07."), "holidays.date") from error


# ---- output ------------------------------------------------------------------------------------


def change_body(row: OrgStatHoliday) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "jurisdiction": row.jurisdiction,
        "action": row.action,
        "code": row.code,
        "name": row.name,
        "name_fr": row.name_fr,
        "date": row.date.isoformat(),
        "observed_on": row.observed_on.isoformat() if row.observed_on else None,
        "reason": row.reason,
    }


def calendar_body(jurisdiction: str, year: int) -> dict[str, Any]:
    language = _language()
    calendar = StatHolidayCalendar.objects.filter(jurisdiction=jurisdiction, year=year).first()
    changes = list(
        OrgStatHoliday.objects.filter(
            jurisdiction=jurisdiction, date__year=year, deleted_at__isnull=True
        ).order_by("date", "action")
    )
    by_date = {c.date: c for c in changes if c.action == OrgHolidayAction.ADD}
    body: dict[str, Any] = {
        "jurisdiction": jurisdiction,
        "jurisdiction_label": str(Jurisdiction(jurisdiction).label),
        "year": year,
        "calendar": None,
        "missing": None,
        "holidays": [],
        "hidden": [change_body(c) for c in changes if c.action == OrgHolidayAction.HIDE],
        "years": sorted(
            StatHolidayCalendar.objects.filter(jurisdiction=jurisdiction)
            .values_list("year", flat=True)
            .distinct()
        ),
    }
    try:
        days = holidays_in_year(jurisdiction, year, current_org())
    except HolidayCalendarMissing as missing:
        body["missing"] = {"code": missing.code, "detail": str(missing)}
        return body
    if calendar is not None:
        body["calendar"] = {
            "source": calendar.source,
            "note": calendar.note,
            "client_confirmed": calendar.client_confirmed,
            "confirmed_on": calendar.confirmed_on.isoformat() if calendar.confirmed_on else None,
        }
    for h in days:
        own = by_date.get(h.date) if h.origin == "organisation" else None
        body["holidays"].append(
            {
                "code": h.code,
                "name": h.label(language),
                "date": h.date.isoformat(),
                "observed_on": h.observed_on.isoformat(),
                "moved": h.observed_on != h.date,
                "origin": h.origin,
                "change": str(own.public_id) if own is not None else None,
                "reason": own.reason if own is not None else "",
            }
        )
    return body


RULE_FIELDS: tuple[str, ...] = (
    "jurisdiction",
    "variant",
    "min_days_employed",
    "qualifying_days",
    "qualifying_window_days",
    "qualifying_counts_paid_days_off",
    "requires_adjacent_days",
    "regular_day_weeks",
    "regular_day_window_weeks",
    "forfeit_on_no_show",
    "lookback_basis",
    "lookback_length",
    "included_earnings",
    "divisor_method",
    "divisor_counts_paid_days_off",
    "substitute_day_allowed",
    "source",
    "note",
    "client_confirmed",
)
RULE_DECIMALS: tuple[str, ...] = (
    "divisor",
    "premium_multiplier",
    "premium_hours_cap",
    "premium_multiplier_after_cap",
    "ineligible_multiplier",
    "substitute_multiplier",
)


def rule_body(row: StatPayRule) -> dict[str, Any]:
    return {
        **{name: getattr(row, name) for name in RULE_FIELDS},
        **{
            name: (None if getattr(row, name) is None else f"{getattr(row, name).normalize():f}")
            for name in RULE_DECIMALS
        },
        "effective_from": row.effective_from.isoformat(),
        "effective_to": row.effective_to.isoformat() if row.effective_to else None,
        "confirmed_on": row.confirmed_on.isoformat() if row.confirmed_on else None,
    }


# ---- input -------------------------------------------------------------------------------------


class ChangeInput(serializers.Serializer[Any]):
    jurisdiction = serializers.ChoiceField(Jurisdiction.choices, required=False)
    action = serializers.ChoiceField(OrgHolidayAction.choices, required=False)
    name = serializers.CharField(max_length=100, allow_blank=True, required=False)
    name_fr = serializers.CharField(max_length=100, allow_blank=True, required=False)
    date = serializers.DateField(required=False)
    observed_on = serializers.DateField(allow_null=True, required=False)
    reason = serializers.CharField(max_length=300, allow_blank=True, required=False)


class AttendanceInput(serializers.Serializer[Any]):
    worker = serializers.UUIDField()
    holiday = serializers.DateField()
    hours_worked = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=24, required=False
    )
    substitute_day = serializers.BooleanField(required=False)
    absent_days = serializers.ListField(child=serializers.DateField(), required=False)
    note = serializers.CharField(max_length=300, allow_blank=True, required=False)


# ---- views -------------------------------------------------------------------------------------


class CalendarView(APIView):
    queryset = OrgStatHoliday._base_manager.none()

    @requires_permission(HOLIDAYS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_holidays_calendar",
        summary="A statutory holiday calendar as the organisation sees it",
        parameters=[
            OpenApiParameter("jurisdiction", OpenApiTypes.STR),
            OpenApiParameter("year", OpenApiTypes.INT),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        raw = request.query_params.get("year") or str(timezone.localdate().year)
        if not raw.isdigit() or not 2000 <= int(raw) <= 2100:
            raise _bad("year", _("Give a year between 2000 and 2100."), "holidays.year")
        return Response(calendar_body(_jurisdiction(request), int(raw)))


def _change(public_id: Any) -> OrgStatHoliday:
    found: OrgStatHoliday | None
    try:
        found = OrgStatHoliday.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    except DjangoValidationError:
        found = None
    if found is None:
        raise NotFound
    return cast(OrgStatHoliday, found)


class ChangeListView(APIView):
    queryset = OrgStatHoliday._base_manager.none()

    @requires_permission(HOLIDAYS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_holidays_change_create",
        summary="Add an organisation holiday or hide a platform holiday (reason required)",
        request=ChangeInput,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(ChangeInput, request.data)
        row = OrgStatHoliday(organisation=current_org())
        for name, value in data.items():
            setattr(row, name, value)
        if not row.jurisdiction:
            row.jurisdiction = default_jurisdiction()
        if not row.action:
            row.action = OrgHolidayAction.ADD
        if row.date is None:
            raise _bad("date", _("Give the holiday's date."), "holidays.date")
        _save(row)
        return Response(change_body(row), status=status.HTTP_201_CREATED)


class ChangeDetailView(APIView):
    queryset = OrgStatHoliday._base_manager.none()

    @requires_permission(HOLIDAYS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="payroll_holidays_change_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(change_body(_change(public_id)))

    @requires_permission(HOLIDAYS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_holidays_change_update",
        request=ChangeInput,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _change(public_id)
        data = _valid(ChangeInput, request.data)
        if row.action == OrgHolidayAction.HIDE:
            raise _bad(
                "action",
                _("A hidden holiday can't be changed: remove it to show the holiday again."),
                "holidays.hidden_locked",
            )
        for name in ("jurisdiction", "action"):
            data.pop(name, None)
        for name, value in data.items():
            setattr(row, name, value)
        _save(row)
        return Response(change_body(row))

    @requires_permission(HOLIDAYS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="payroll_holidays_change_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        _change(public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class StatPayRuleListView(APIView):
    queryset = OrgStatHoliday._base_manager.none()

    @requires_permission(HOLIDAYS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_stat_pay_rules",
        summary="The statutory holiday pay rules in force (platform data)",
        parameters=[
            OpenApiParameter("jurisdiction", OpenApiTypes.STR),
            OpenApiParameter("on", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        day = _date(request, "on") or timezone.localdate()
        rows = StatPayRule.objects.on(day).order_by("jurisdiction", "variant")
        if request.query_params.get("jurisdiction"):
            rows = rows.filter(jurisdiction=_jurisdiction(request))
        return Response({"on": day.isoformat(), "results": [rule_body(r) for r in rows]})


def _run(public_id: Any) -> PayRun:
    found: PayRun | None = PayRun.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound(_("There's no pay run with this id in this organisation."))
    return found


def panel_body(run: PayRun, as_of: dt.date | None = None) -> dict[str, Any]:
    from numo9.payroll.runs import EDITABLE

    from .payrun import stat_holiday_panel

    return {
        "run": str(run.public_id),
        "status": run.status,
        "stale": run.stale,
        "editable": run.status in EDITABLE,
        **stat_holiday_panel(run, as_of),
    }


def _refused(error: PayRunRefused) -> Response:
    message = error.message % error.params if error.params else error.message
    return Response({"code": error.code, "detail": str(message)}, status=status.HTTP_409_CONFLICT)


class RunPanelView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_run_stat_holidays",
        summary="Statutory holidays in this period: eligibility, formula, holiday pay, premium",
        parameters=[OpenApiParameter("as_of", OpenApiTypes.DATE)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(panel_body(_run(public_id), _date(request, "as_of")))


class RunAttendanceView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_run_stat_holiday_attendance",
        summary="Record hours worked, a substitute day or absences around a holiday",
        request=AttendanceInput,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        from .payrun import holidays_for

        run = _run(public_id)  # another organisation's run: 404 before any validation
        payload = AttendanceInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        try:
            with transaction.atomic():
                current = locked(run)
                assert_editable(current)
                line = (
                    current.lines.select_related("worker")
                    .filter(worker__public_id=data["worker"])
                    .first()
                )
                if line is None:
                    raise _bad(
                        "worker",
                        _("This employee isn't in the pay run."),
                        "holidays.attendance.worker",
                    )
                try:
                    days_off = {h.observed_on for h in holidays_for(current, line.province)}
                except HolidayCalendarMissing as missing:
                    raise _bad("holiday", str(missing), missing.code) from missing
                if data["holiday"] not in days_off:
                    raise _bad(
                        "holiday",
                        _("%(day)s isn't a statutory holiday day off in this pay period.")
                        % {"day": data["holiday"].isoformat()},
                        "holidays.attendance.not_a_holiday",
                    )
                row = HolidayAttendance.objects.filter(
                    run=current, worker=line.worker, holiday=data["holiday"]
                ).first() or HolidayAttendance(
                    organisation=current_org(),
                    run=current,
                    worker=line.worker,
                    holiday=data["holiday"],
                )
                for name in ("hours_worked", "substitute_day", "note"):
                    if name in data:
                        setattr(row, name, data[name])
                if "absent_days" in data:
                    row.absent_days = [d.isoformat() for d in data["absent_days"]]
                if row.substitute_day:
                    self._check_substitute(line, data["holiday"])
                try:
                    row.full_clean(exclude=["organisation", "run", "worker"])
                except (DjangoValidationError, HolidayError) as error:
                    raise drf_errors(error) from error
                row.save()
                mark_edited(current)
        except PayRunRefused as error:
            return _refused(error)
        run.refresh_from_db()
        return Response(panel_body(run))

    @staticmethod
    def _check_substitute(line: Any, holiday: dt.date) -> None:
        from .models import stat_pay_rule_for

        rule = stat_pay_rule_for(line.province, holiday, hire_date=line.worker.hire_date)
        if rule is None or not rule.substitute_day_allowed:
            raise _bad(
                "substitute_day",
                _("This province's rule doesn't allow a substitute day instead of premium pay."),
                "holidays.statpay.substitute_not_allowed",
            )
