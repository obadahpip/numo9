"""Leave API (M-03-T10), under ``/api/v1/o/<org>/leave/``.

- ``policies`` — ``GET`` the leave policies (``archived=true`` adds archived ones, ``active``
  filters) / ``POST`` one (``LeavePolicy`` fields; model validation codes ``leave.policy.…``);
  ``policies/<id>`` — ``GET`` / ``PATCH`` / ``DELETE`` (archive: soft delete, the name is free
  again; entries and requests keep pointing at it);
- ``requests`` — ``GET`` (filters ``worker``, ``policy``, ``status`` — comma list —, ``from`` /
  ``to`` — overlapping these days —, ``department``; newest first, ``limit`` 1–500 / ``offset``)
  / ``POST`` ``{worker, policy, start_date, end_date, starts_afternoon, ends_morning, hours,
  note, submit}`` — a draft, submitted at once with ``submit: true`` (routing + notification);
- ``requests/<id>`` — ``GET``;
- ``requests/<id>/status`` — ``POST`` ``{action: submit | cancel, reason}``;
- ``requests/<id>/decision`` — ``POST`` ``{decision: approve | reject, reason}`` (reason required
  to reject);
- ``requests/decisions`` — ``POST`` ``{ids: [...], decision, reason}``: bulk approve / reject (the
  approval inbox, M-03-T13) — each request decided on its own (one refusal doesn't undo the
  others): ``{decided: [ids], failed: [{id, code, detail}]}``;
- ``requests/preview`` — ``GET`` the live balance preview of the request modal (M-03-T12):
  available, requested, after, verdict ``ok`` / ``check`` / ``fix`` with its code, the working
  dates and the statutory holidays not counted;
- ``inbox`` — ``GET`` the requests waiting for the signed-in person (``tab=waiting``, default:
  sent to them as manager, or to HR), every pending request HR may decide (``tab=all``, HR only)
  or decided by them (``tab=decided``), with the flags the inbox shows: overlap with a colleague
  of the same department, the balance after (going negative within the policy), holidays not
  counted;
- ``balances`` — ``GET`` (``worker`` — one employee with entitlement detail —, else every active
  employee; ``policy``; ``as_of``): balance, pending (submitted) and available days per worker
  and applicable policy;
- ``balances/statement`` — ``GET`` ``worker``, ``policy``, ``year``: the ledger lines with the
  running balance from the balance brought forward (the Leave tab, M-03-T14);
- ``adjustments`` — ``POST`` ``{worker, policy, days | hours, effective_date, reason}``: a manual
  correction (either sign; reason required; the entry's audit event records who and why);
- ``calendar`` — ``GET`` ``from`` / ``to`` (at most 93 days), ``department``, ``worker``,
  ``status`` (default submitted + approved): the employees shown, their leave in the window and
  the statutory holidays of their provinces (the leave calendar, M-03-T11).

Feature keys ``payroll.hr_leave.read`` / ``.write`` (402 naming Payroll without the product).
Permissions ``hr.leave.view`` / ``hr.leave.edit``; the inbox and the decisions are open to every
member (``organisation.profile.view``) and the routing service decides who may act (the manager
the request was sent to, or ``hr.leave.approve``; never the requester — 403
``approval.self_approval``; someone else → 403 ``leave.request.not_approver``). Another
organisation's record is a 404.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.holidays.services import HolidayCalendarMissing, holidays_between
from numo9.i18n.errors import CatalogueError
from numo9.people.models import Worker, WorkerAssignment, WorkerStatus, WorkerType
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm

from . import accrual, ledger, requests, routing, working_days
from .models import (
    FEDERAL,
    NO_BALANCE_TYPES,
    AccrualMethod,
    LeaveEntry,
    LeaveError,
    LeavePolicy,
    LeaveRequest,
    LeaveType,
    RequestStatus,
    RouteKind,
    VacationPayMode,
)
from .permissions import LEAVE_APPROVE, LEAVE_EDIT, LEAVE_VIEW

READ = "payroll.hr_leave.read"
WRITE = "payroll.hr_leave.write"
MEMBER = "organisation.profile.view"  # every role here: the service decides (module docstring)
DEFAULT_LIMIT, MAX_LIMIT = 200, 500
MAX_BULK = 200
MAX_CALENDAR_DAYS = 93
S = RequestStatus


# ---- helpers -----------------------------------------------------------------------------------


def _one(model: Any, public_id: Any, *, archived: bool = False) -> Any:
    try:
        rows = model.objects.filter(public_id=public_id)
        if not archived and hasattr(model, "deleted_at"):
            rows = rows.filter(deleted_at__isnull=True)
        found = rows.first()
    except DjangoValidationError:
        found = None
    if found is None:
        raise NotFound
    return found


def _ref(model: Any, public_id: Any, field: str) -> Any:
    try:
        found = (
            model.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
            if public_id not in (None, "")
            else None
        )
    except DjangoValidationError:
        found = None
    if found is None:
        raise drf_errors(
            DjangoValidationError(
                {field: DjangoValidationError(_("There's no such record."), code="invalid")}
            )
        )
    return found


def _num(value: Decimal | None) -> str | None:
    """A decimal without trailing zeros (``4``, ``0.5``, ``-2.25``)."""
    if value is None:
        return None
    text = format(Decimal(value).normalize(), "f")
    return "0" if text in ("-0", "0E-4") else text


def _date(raw: Any, field: str, default: dt.date | None = None) -> dt.date:
    if raw in (None, ""):
        if default is None:
            raise drf_errors(
                DjangoValidationError(
                    {field: DjangoValidationError(_("This field is required."), code="required")}
                )
            )
        return default
    try:
        return dt.date.fromisoformat(str(raw))
    except ValueError as error:
        raise drf_errors(
            DjangoValidationError(
                {field: DjangoValidationError(_("Enter a date as YYYY-MM-DD."), code="invalid")}
            )
        ) from error


def _flag(raw: Any) -> bool:
    return str(raw or "").lower() in ("1", "true", "yes")


def _valid(serializer: type[serializers.Serializer[Any]], data: Any) -> dict[str, Any]:
    incoming = serializer(data=data)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def _guard(error: Exception) -> Exception:
    """A service refusal as the API answer: field errors (400), or 403
    ``leave.request.not_approver`` when the request waits for someone else."""
    if isinstance(error, LeaveError):
        items = [item for found in error.error_dict.values() for item in found]
        for item in items:
            if item.code == "leave.request.not_approver":
                message = " ".join(str(m) for m in item.messages)
                return PermissionDenied(message, code="leave.request.not_approver")
        return drf_errors(error)
    return error


def _today() -> dt.date:
    return timezone.localdate()


def _person(worker: Worker | None) -> dict[str, str] | None:
    if worker is None:
        return None
    return {"id": str(worker.public_id), "name": worker.display_name}


def _user_name(user: Any) -> str | None:
    if user is None:
        return None
    return str(getattr(user, "name", "") or getattr(user, "email", ""))


def _department_ids(workers: list[Worker], day: dt.date) -> dict[int, dict[str, str]]:
    """The department of each worker's primary position on ``day``."""
    rows = (
        WorkerAssignment.objects.filter(
            worker__in=workers,
            is_primary=True,
            deleted_at__isnull=True,
            effective_from__lte=day,
        )
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=day))
        .select_related("position__department")
    )
    return {
        a.worker_id: {
            "id": str(a.position.department.public_id),
            "code": a.position.department.code,
            "name": a.position.department.name,
        }
        for a in rows
    }


def _in_department(rows: QuerySet[Any], department: Any, day: dt.date, prefix: str = "") -> Any:
    try:
        return rows.filter(
            **{
                f"{prefix}assignments__is_primary": True,
                f"{prefix}assignments__deleted_at__isnull": True,
                f"{prefix}assignments__effective_from__lte": day,
                f"{prefix}assignments__position__department__public_id": department,
            }
        ).filter(
            Q(**{f"{prefix}assignments__effective_to__isnull": True})
            | Q(**{f"{prefix}assignments__effective_to__gte": day})
        )
    except DjangoValidationError as error:
        raise drf_errors(
            DjangoValidationError({"department": DjangoValidationError(str(error), "invalid")})
        ) from error


# ---- output ------------------------------------------------------------------------------------

POLICY_FIELDS = (
    "name",
    "leave_type",
    "accrual_method",
    "jurisdiction",
    "follows_rule",
    "carry_over_expiry_months",
    "allow_negative",
    "keep_service_on_rehire",
    "vacation_pay_mode",  # N-13-T08
    "active",
)
POLICY_DECIMALS = (
    "accrual_rate",
    "annual_days",
    "hours_per_day",
    "carry_over_cap_days",
    "negative_limit_days",
)


def policy_body(row: LeavePolicy) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        **{name: getattr(row, name) for name in POLICY_FIELDS},
        **{name: _num(getattr(row, name)) for name in POLICY_DECIMALS},
        "has_balance": row.leave_type not in NO_BALANCE_TYPES,
        "archived": row.deleted_at is not None,
    }


def _policy_ref(row: LeavePolicy) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "name": row.name,
        "leave_type": row.leave_type,
        "has_balance": row.leave_type not in NO_BALANCE_TYPES,
        "hours_per_day": _num(row.hours_per_day),
    }


def request_body(row: LeaveRequest, user: Any = None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": str(row.public_id),
        "worker": {**(_person(row.worker) or {}), "province": row.worker.province_of_employment},
        "policy": _policy_ref(row.policy),
        "start_date": row.start_date,
        "end_date": row.end_date,
        "starts_afternoon": row.starts_afternoon,
        "ends_morning": row.ends_morning,
        "hours": _num(row.hours),
        "days": _num(row.days),
        "hours_total": _num(row.hours_total),
        "note": row.note,
        "status": row.status,
        "submitted_at": row.submitted_at,
        "submitted_by": _user_name(row.submitted_by),
        "decided_at": row.decided_at,
        "decided_by": _user_name(row.decided_by),
        "decision_reason": row.decision_reason,
        "routed_to": row.routed_to,
        "approver": _user_name(row.approver),
        "allowed_actions": requests.allowed(row),
        "created_at": row.created_at,
    }
    if user is not None:
        body["can_decide"] = row.status == S.SUBMITTED and routing.can_decide(row, user)
    return body


def entry_body(line: ledger.StatementLine | LeaveEntry) -> dict[str, Any]:
    entry = line.entry if isinstance(line, ledger.StatementLine) else line
    body = {
        "id": str(entry.public_id),
        "kind": entry.kind,
        "effective_date": entry.effective_date,
        "days": _num(entry.days),
        "hours": _num(entry.hours),
        "amount": None if entry.amount is None else f"{entry.amount:.2f}",
        "reason": entry.reason,
        "source": entry.source_key,
        "expires_on": entry.expires_on,
        "request": str(entry.request.public_id) if entry.request_id and entry.request else None,
        "created_by": _user_name(entry.created_by),
        "created_at": entry.created_at,
    }
    if isinstance(line, ledger.StatementLine):
        body["balance_days"] = _num(line.days)
        body["balance_hours"] = _num(line.hours)
    return body


def holiday_bodies(
    worker: Worker, start: dt.date, end: dt.date, jurisdiction: str = ""
) -> list[dict[str, Any]]:
    """The statutory holidays (with names) the working-day count skipped for this worker."""
    org = worker.organisation
    found: dict[dt.date, dict[str, Any]] = {}
    if jurisdiction == FEDERAL:
        segments = [(start, end, FEDERAL)]
    else:
        segments = working_days.province_segments(worker, start, end)
    for seg_start, seg_end, where in segments:
        try:
            days = holidays_between(seg_start, seg_end, where, org)
        except HolidayCalendarMissing:
            continue
        for h in days:
            for day in sorted(h.days_off):
                if seg_start <= day <= seg_end and day.weekday() < 5:
                    found[day] = {
                        "date": day,
                        "name": h.name,
                        "name_fr": h.name_fr,
                        "observed": day != h.date,
                        "jurisdiction": where,
                    }
    return [found[day] for day in sorted(found)]


# ---- input -------------------------------------------------------------------------------------


class PolicyInput(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=100, required=False)
    leave_type = serializers.ChoiceField(LeaveType.choices, required=False)
    accrual_method = serializers.ChoiceField(AccrualMethod.choices, required=False)
    jurisdiction = serializers.CharField(max_length=3, allow_blank=True, required=False)
    follows_rule = serializers.BooleanField(required=False)
    accrual_rate = serializers.DecimalField(
        max_digits=8, decimal_places=4, allow_null=True, required=False
    )
    annual_days = serializers.DecimalField(
        max_digits=6, decimal_places=2, allow_null=True, required=False
    )
    hours_per_day = serializers.DecimalField(max_digits=4, decimal_places=2, required=False)
    carry_over_cap_days = serializers.DecimalField(
        max_digits=6, decimal_places=2, allow_null=True, required=False
    )
    carry_over_expiry_months = serializers.IntegerField(
        min_value=0, allow_null=True, required=False
    )
    allow_negative = serializers.BooleanField(required=False)
    negative_limit_days = serializers.DecimalField(
        max_digits=6, decimal_places=2, allow_null=True, required=False
    )
    keep_service_on_rehire = serializers.BooleanField(required=False)
    vacation_pay_mode = serializers.ChoiceField(VacationPayMode.choices, required=False)
    active = serializers.BooleanField(required=False)


class RequestInput(serializers.Serializer[Any]):
    worker = serializers.UUIDField()
    policy = serializers.UUIDField()
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    starts_afternoon = serializers.BooleanField(default=False)
    ends_morning = serializers.BooleanField(default=False)
    hours = serializers.DecimalField(max_digits=5, decimal_places=2, allow_null=True, default=None)
    note = serializers.CharField(max_length=500, allow_blank=True, default="")
    submit = serializers.BooleanField(default=False)


class StatusInput(serializers.Serializer[Any]):
    action = serializers.ChoiceField(["submit", "cancel"])
    reason = serializers.CharField(max_length=500, allow_blank=True, default="")


class DecisionInput(serializers.Serializer[Any]):
    decision = serializers.ChoiceField(["approve", "reject"])
    reason = serializers.CharField(max_length=500, allow_blank=True, default="")


class BulkDecisionInput(DecisionInput):
    ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=MAX_BULK)


class AdjustmentInput(serializers.Serializer[Any]):
    worker = serializers.UUIDField()
    policy = serializers.UUIDField()
    days = serializers.DecimalField(max_digits=9, decimal_places=4, allow_null=True, default=None)
    hours = serializers.DecimalField(max_digits=9, decimal_places=2, allow_null=True, default=None)
    effective_date = serializers.DateField(required=False)
    reason = serializers.CharField(max_length=500, allow_blank=True, default="")


# ---- policies ----------------------------------------------------------------------------------


def _save_policy(row: LeavePolicy, data: dict[str, Any]) -> None:
    for name, value in data.items():
        setattr(row, name, value)
    try:
        with transaction.atomic():
            row.full_clean(exclude=["organisation"])
            row.save()
    except DjangoValidationError as error:
        raise drf_errors(error) from error


class PolicyListView(APIView):
    queryset = LeavePolicy._base_manager.none()

    @requires_permission(LEAVE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="leave_policies_list",
        parameters=[
            OpenApiParameter("archived", OpenApiTypes.BOOL),
            OpenApiParameter("active", OpenApiTypes.BOOL),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = LeavePolicy.objects.all()
        if not _flag(request.query_params.get("archived")):
            rows = rows.filter(deleted_at__isnull=True)
        if "active" in request.query_params:
            rows = rows.filter(active=_flag(request.query_params.get("active")))
        return Response({"results": [policy_body(p) for p in rows.order_by("leave_type", "name")]})

    @requires_permission(LEAVE_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="leave_policies_create",
        request=PolicyInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.tenancy.context import current_org

        data = _valid(PolicyInput, request.data)
        row = LeavePolicy(organisation=current_org())
        _save_policy(row, data)
        return Response(policy_body(row), status=status.HTTP_201_CREATED)


class PolicyDetailView(APIView):
    queryset = LeavePolicy._base_manager.none()

    @requires_permission(LEAVE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="leave_policy_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(policy_body(_one(LeavePolicy, public_id, archived=True)))

    @requires_permission(LEAVE_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="leave_policy_update",
        request=PolicyInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(LeavePolicy, public_id)
        _save_policy(row, _valid(PolicyInput, request.data))
        return Response(policy_body(row))

    @requires_permission(LEAVE_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="leave_policy_archive", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        _one(LeavePolicy, public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---- requests ----------------------------------------------------------------------------------


def _requests() -> QuerySet[LeaveRequest]:
    return LeaveRequest.objects.filter(deleted_at__isnull=True).select_related(
        "worker", "policy", "submitted_by", "decided_by", "approver"
    )


REQUEST_FILTERS = [
    OpenApiParameter("worker", OpenApiTypes.UUID),
    OpenApiParameter("policy", OpenApiTypes.UUID),
    OpenApiParameter("status", OpenApiTypes.STR, description="Comma-separated statuses"),
    OpenApiParameter("from", OpenApiTypes.DATE),
    OpenApiParameter("to", OpenApiTypes.DATE),
    OpenApiParameter("department", OpenApiTypes.UUID),
    OpenApiParameter("limit", OpenApiTypes.INT),
    OpenApiParameter("offset", OpenApiTypes.INT),
]


def _int(raw: Any, default: int, low: int, high: int) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, value))


class RequestListView(APIView):
    queryset = LeaveRequest._base_manager.none()

    @requires_permission(LEAVE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="leave_requests_list",
        parameters=REQUEST_FILTERS,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        rows = _requests()
        if params.get("worker"):
            rows = rows.filter(worker=_ref(Worker, params["worker"], "worker"))
        if params.get("policy"):
            rows = rows.filter(policy=_ref(LeavePolicy, params["policy"], "policy"))
        if params.get("status"):
            wanted = [s for s in str(params["status"]).split(",") if s in S.values]
            rows = rows.filter(status__in=wanted)
        if params.get("from"):
            rows = rows.filter(end_date__gte=_date(params["from"], "from"))
        if params.get("to"):
            rows = rows.filter(start_date__lte=_date(params["to"], "to"))
        if params.get("department"):
            rows = _in_department(rows, params["department"], _today(), "worker__")
        rows = rows.distinct().order_by("-start_date", "-id")
        limit = _int(params.get("limit"), DEFAULT_LIMIT, 1, MAX_LIMIT)
        offset = _int(params.get("offset"), 0, 0, 10**9)
        total = rows.count()
        page = list(rows[offset : offset + limit])
        return Response(
            {
                "count": total,
                "results": [request_body(r, request.user) for r in page],
            }
        )

    @requires_permission(LEAVE_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="leave_requests_create",
        request=RequestInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(RequestInput, request.data)
        worker = _ref(Worker, data["worker"], "worker")
        policy = _ref(LeavePolicy, data["policy"], "policy")
        try:
            with transaction.atomic():
                row = requests.create(
                    worker,
                    policy,
                    data["start_date"],
                    data["end_date"],
                    starts_afternoon=data["starts_afternoon"],
                    ends_morning=data["ends_morning"],
                    hours=data["hours"],
                    note=data["note"],
                    user=request.user,
                )
                if data["submit"]:
                    row = requests.submit(row, request.user)
        except LeaveError as error:
            raise _guard(error) from error
        return Response(request_body(row, request.user), status=status.HTTP_201_CREATED)


class RequestDetailView(APIView):
    queryset = LeaveRequest._base_manager.none()

    @requires_permission(LEAVE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="leave_request_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(LeaveRequest, public_id)
        body = request_body(row, request.user)
        body["holidays"] = holiday_bodies(
            row.worker, row.start_date, row.end_date, row.policy.jurisdiction
        )
        return Response(body)


class RequestStatusView(APIView):
    queryset = LeaveRequest._base_manager.none()

    @requires_permission(LEAVE_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="leave_request_status",
        request=StatusInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(LeaveRequest, public_id)
        data = _valid(StatusInput, request.data)
        try:
            if data["action"] == "submit":
                row = requests.submit(row, request.user)
            else:
                row = requests.cancel(row, request.user, data["reason"])
        except LeaveError as error:
            raise _guard(error) from error
        return Response(request_body(row, request.user))


def _decide(row: LeaveRequest, decision: str, reason: str, user: Any) -> LeaveRequest:
    if decision == "approve":
        return requests.approve(row, user)
    return requests.reject(row, user, reason)


def _reason_required(data: dict[str, Any]) -> None:
    if data["decision"] == "reject" and not data["reason"].strip():
        raise drf_errors(
            LeaveError.on(
                "reason",
                _("Say why the request is rejected: the employee reads it."),
                "leave.request.reason",
            )
        )


class RequestDecisionView(APIView):
    queryset = LeaveRequest._base_manager.none()

    @requires_permission(MEMBER)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="leave_request_decide",
        request=DecisionInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(LeaveRequest, public_id)
        data = _valid(DecisionInput, request.data)
        _reason_required(data)
        try:
            row = _decide(row, data["decision"], data["reason"], request.user)
        except LeaveError as error:
            raise _guard(error) from error
        return Response(request_body(row, request.user))


def _error_of(error: Exception) -> tuple[str, str]:
    if isinstance(error, LeaveError):
        item = next(item for items in error.error_dict.values() for item in items)
        return str(item.code or "invalid"), " ".join(str(m) for m in item.messages)
    if isinstance(error, CatalogueError):
        return str(error.get_codes()), str(error.detail)
    return "invalid", str(error)


class BulkDecisionView(APIView):
    queryset = LeaveRequest._base_manager.none()

    @requires_permission(MEMBER)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="leave_requests_decide_bulk",
        request=BulkDecisionInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(BulkDecisionInput, request.data)
        _reason_required(data)
        ids = list(dict.fromkeys(data["ids"]))
        found = {r.public_id: r for r in _requests().filter(public_id__in=ids)}
        decided: list[str] = []
        failed: list[dict[str, str]] = []
        for public_id in ids:
            row = found.get(public_id)
            if row is None:
                failed.append(
                    {"id": str(public_id), "code": "not_found", "detail": _("Not found.")}
                )
                continue
            try:
                with transaction.atomic():
                    _decide(row, data["decision"], data["reason"], request.user)
            except (LeaveError, CatalogueError) as error:
                code, detail = _error_of(error)
                failed.append({"id": str(public_id), "code": code, "detail": detail})
                continue
            decided.append(str(public_id))
        return Response({"decision": data["decision"], "decided": decided, "failed": failed})


class PreviewView(APIView):
    queryset = LeaveRequest._base_manager.none()

    @requires_permission(LEAVE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="leave_requests_preview",
        parameters=[
            OpenApiParameter("worker", OpenApiTypes.UUID, required=True),
            OpenApiParameter("policy", OpenApiTypes.UUID, required=True),
            OpenApiParameter("start_date", OpenApiTypes.DATE, required=True),
            OpenApiParameter("end_date", OpenApiTypes.DATE, required=True),
            OpenApiParameter("starts_afternoon", OpenApiTypes.BOOL),
            OpenApiParameter("ends_morning", OpenApiTypes.BOOL),
            OpenApiParameter("hours", OpenApiTypes.NUMBER),
            OpenApiParameter("exclude", OpenApiTypes.UUID, description="The request being edited"),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        worker = _ref(Worker, params.get("worker"), "worker")
        policy = _ref(LeavePolicy, params.get("policy"), "policy")
        start, end, hours, flags = preview_params(params)
        exclude = (
            LeaveRequest.objects.filter(public_id=params["exclude"]).first()
            if params.get("exclude")
            else None
        )
        return Response(preview_body(worker, policy, start, end, hours, exclude, **flags))


def preview_params(params: Any) -> tuple[dt.date, dt.date, Decimal | None, dict[str, bool]]:
    """``start_date``, ``end_date``, ``hours`` and the part-day flags of a preview query."""
    start = _date(params.get("start_date"), "start_date")
    end = _date(params.get("end_date"), "end_date", start)
    if end < start:
        raise drf_errors(
            LeaveError.on(
                "end_date",
                _("The last day can't be before the first day."),
                "leave.request.dates",
            )
        )
    hours: Decimal | None = None
    if params.get("hours"):
        try:
            hours = Decimal(str(params["hours"]))
        except ArithmeticError as error:
            raise drf_errors(
                DjangoValidationError(
                    {"hours": DjangoValidationError(_("Enter a number."), code="invalid")}
                )
            ) from error
    flags = {
        "starts_afternoon": _flag(params.get("starts_afternoon")),
        "ends_morning": _flag(params.get("ends_morning")),
    }
    return start, end, hours, flags


def preview_body(
    worker: Worker,
    policy: LeavePolicy,
    start: dt.date,
    end: dt.date,
    hours: Decimal | None = None,
    exclude: LeaveRequest | None = None,
    **flags: bool,
) -> dict[str, Any]:
    """The live balance preview of a request (the request modal; self-service reuses it)."""
    try:
        seen = requests.preview(worker, policy, start, end, hours=hours, exclude=exclude, **flags)
        counted = working_days.count(worker, start, end, jurisdiction=policy.jurisdiction, **flags)
    except LeaveError as error:
        raise _guard(error) from error
    balance = ledger.balance(worker, policy) if policy.leave_type not in NO_BALANCE_TYPES else None
    pending = (
        requests.pending_days(worker, policy, exclude)
        if policy.leave_type not in NO_BALANCE_TYPES
        else None
    )
    return {
        "worker": _person(worker),
        "policy": {
            **_policy_ref(policy),
            "allow_negative": policy.allow_negative,
            "negative_limit_days": _num(policy.negative_limit_days),
        },
        "start_date": start,
        "end_date": end,
        "calendar_days": (end - start).days + 1,
        "weekend_days": sum(
            1
            for n in range((end - start).days + 1)
            if (start + dt.timedelta(days=n)).weekday() >= 5
        ),
        "holidays": holiday_bodies(worker, start, end, policy.jurisdiction),
        "working_dates": list(counted.dates),
        "requested": _num(seen.requested),
        "requested_hours": _num(
            hours if hours is not None else ledger.to_hours(seen.requested, policy)
        ),
        "balance": None if balance is None else _num(balance.days),
        "pending": _num(pending),
        "available": _num(seen.available),
        "after": _num(seen.after),
        "verdict": seen.verdict,
        "code": seen.code,
        "approver": _approver_preview(worker, start),
    }


def _approver_preview(worker: Worker, start: dt.date) -> dict[str, Any]:
    """Who the request would go to (the request modal's approver line)."""
    from numo9.people.assignments import reports_to

    manager = reports_to(worker, start)
    if manager is not None and routing.user_for_worker(manager) is not None:
        return {"kind": "manager", "name": manager.display_name}
    return {"kind": "hr", "name": None}


# ---- inbox -------------------------------------------------------------------------------------


def _flags(row: LeaveRequest, departments: dict[int, dict[str, str]]) -> dict[str, Any]:
    """Inbox flags: colleagues of the same department off on some of the days, the balance after
    the request (and whether it goes below zero within the policy), the holidays not counted."""
    mine = departments.get(row.worker_id)
    overlap: list[str] = []
    if mine is not None:
        others = list(
            _requests()
            .filter(
                status__in=[S.SUBMITTED, S.APPROVED],
                start_date__lte=row.end_date,
                end_date__gte=row.start_date,
            )
            .exclude(worker_id=row.worker_id)
        )
        unknown = [r.worker for r in others if r.worker_id not in departments]
        if unknown:
            departments.update(_department_ids(unknown, _today()))
        overlap = sorted(
            {
                r.worker.display_name
                for r in others
                if departments.get(r.worker_id, {}).get("id") == mine["id"]
            }
        )
    negative = None
    after = None
    if row.policy.leave_type not in NO_BALANCE_TYPES:
        seen = requests.preview(
            row.worker,
            row.policy,
            row.start_date,
            row.end_date,
            starts_afternoon=row.starts_afternoon,
            ends_morning=row.ends_morning,
            hours=row.hours,
            exclude=row,
        )
        after = _num(seen.after)
        if seen.verdict != requests.OK:
            negative = {
                "after": after,
                "verdict": seen.verdict,
                "code": seen.code,
                "limit": _num(row.policy.negative_limit_days),
            }
    return {
        "department": mine,
        "overlap": overlap,
        "after": after,
        "negative": negative,
        "holidays": holiday_bodies(
            row.worker, row.start_date, row.end_date, row.policy.jurisdiction
        ),
    }


TABS = ("waiting", "all", "decided")


class InboxView(APIView):
    """The approval inbox (M-03-T13): ``waiting`` — the requests sent to the signed-in person
    (as manager, or to HR when they hold ``hr.leave.approve``); ``all`` — every pending request
    HR may decide (HR only; someone else gets their own ``waiting`` list); ``decided`` — the
    requests they approved or rejected. Their own requests are never listed (no self-approval)."""

    queryset = LeaveRequest._base_manager.none()

    @requires_permission(MEMBER)
    @requires_feature(READ)
    @extend_schema(
        operation_id="leave_inbox",
        parameters=[OpenApiParameter("tab", OpenApiTypes.STR, enum=list(TABS))],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.tenancy.context import current_org

        user: Any = request.user
        organisation = current_org()
        hr = organisation is not None and has_perm(user, organisation, LEAVE_APPROVE.key)
        pending = _requests().filter(status=S.SUBMITTED)
        if not hr:
            pending = pending.filter(approver=user)
        rows = list(pending.order_by("start_date", "id")[:MAX_LIMIT])
        everything = [r for r in rows if routing.can_decide(r, user)]
        waiting = [
            r
            for r in everything
            if r.approver_id == user.pk or (hr and r.routed_to == RouteKind.HR)
        ]
        decided_rows = list(
            _requests()
            .filter(decided_by=user, status__in=[S.APPROVED, S.REJECTED])
            .order_by("-decided_at")[:MAX_LIMIT]
        )
        tab = request.query_params.get("tab") or "waiting"
        tab = tab if tab in TABS and (tab != "all" or hr) else "waiting"
        shown = {"waiting": waiting, "all": everything, "decided": decided_rows}[tab]
        departments = _department_ids([r.worker for r in shown], _today())
        results = []
        for row in shown:
            body = request_body(row, user)
            body["flags"] = _flags(row, departments)
            results.append(body)
        return Response(
            {
                "tab": tab,
                "is_hr": hr,
                "counts": {
                    "waiting": len(waiting),
                    "all": len(everything) if hr else 0,
                    "decided": len(decided_rows),
                },
                "results": results,
            }
        )


# ---- balances ----------------------------------------------------------------------------------


def _employees() -> QuerySet[Worker]:
    return Worker.objects.filter(
        deleted_at__isnull=True,
        type=WorkerType.EMPLOYEE,
        status__in=[WorkerStatus.ACTIVE, WorkerStatus.ON_LEAVE],
    ).order_by("legal_last_name", "legal_first_name", "id")


def _entitlement(policy: LeavePolicy, worker: Worker, day: dt.date) -> dict[str, Any]:
    got = accrual.entitlement(policy, worker, day)
    step = accrual.next_step(policy, worker, day)
    return {
        "years_of_service": got.years,
        "pct": _num(got.pct),
        "per_hour": _num(got.per_hour),
        "annual_days": _num(got.annual_days),
        "weeks": _num(got.rule.weeks) if got.rule is not None else None,
        "rule": (
            {
                "jurisdiction": got.rule.jurisdiction,
                "source": got.rule.source,
                "client_confirmed": got.rule.client_confirmed,
            }
            if got.rule is not None
            else None
        ),
        "next_step": (
            {
                "on": step[0],
                "years": step[1].service_years,
                "pct": _num(step[1].vacation_pct),
                "weeks": _num(step[1].weeks),
                "days": _num(step[1].days),
            }
            if step is not None
            else None
        ),
    }


def balance_row(
    worker: Worker, policy: LeavePolicy, day: dt.date, detail: bool = False
) -> dict[str, Any]:
    held = ledger.balance(worker, policy, as_of=day)
    pending = requests.pending_days(worker, policy)
    body: dict[str, Any] = {
        "worker": _person(worker),
        "policy": _policy_ref(policy),
        "days": _num(held.days),
        "hours": _num(held.hours),
        "amount": f"{held.amount:.2f}" if held.amount else None,
        "pending": _num(pending),
        "available": _num(held.days - pending),
        "entries": held.entries,
    }
    if detail:
        body["entitlement"] = _entitlement(policy, worker, day)
    return body


class BalanceListView(APIView):
    queryset = LeaveEntry._base_manager.none()

    @requires_permission(LEAVE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="leave_balances_list",
        parameters=[
            OpenApiParameter("worker", OpenApiTypes.UUID),
            OpenApiParameter("policy", OpenApiTypes.UUID),
            OpenApiParameter("as_of", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        day = _date(params.get("as_of"), "as_of", _today())
        one = params.get("worker")
        workers = [_ref(Worker, one, "worker")] if one else list(_employees()[:MAX_LIMIT])
        policy = _ref(LeavePolicy, params["policy"], "policy") if params.get("policy") else None
        results = []
        for worker in workers:
            policies = [policy] if policy else accrual.policies_for(worker, day)
            if one and not policy:
                # A worker's own tab also lists policies they have entries under (moved
                # province, archived policy) so no balance hides.
                seen = {p.pk for p in policies}
                extra = LeavePolicy._base_manager.filter(
                    entries__worker=worker, organisation_id=worker.organisation_id
                ).exclude(pk__in=seen)
                policies += list(extra.distinct())
            for p in policies:
                if p.leave_type in NO_BALANCE_TYPES:
                    continue
                results.append(balance_row(worker, p, day, detail=bool(one)))
        return Response({"as_of": day, "results": results})


class StatementView(APIView):
    queryset = LeaveEntry._base_manager.none()

    @requires_permission(LEAVE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="leave_balance_statement",
        parameters=[
            OpenApiParameter("worker", OpenApiTypes.UUID, required=True),
            OpenApiParameter("policy", OpenApiTypes.UUID, required=True),
            OpenApiParameter("year", OpenApiTypes.INT),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        worker = _ref(Worker, params.get("worker"), "worker")
        policy = _one(LeavePolicy, params.get("policy"), archived=True)
        year = _int(params.get("year"), 0, 0, 9999) or None
        lines = ledger.statement(worker, policy, year)
        brought = (
            ledger.balance(worker, policy, as_of=dt.date(year - 1, 12, 31))
            if year
            else ledger.LeaveBalance()
        )
        return Response(
            {
                "worker": _person(worker),
                "policy": _policy_ref(policy),
                "year": year,
                "brought_forward": {"days": _num(brought.days), "hours": _num(brought.hours)},
                "results": [entry_body(line) for line in lines],
            }
        )


class AdjustmentView(APIView):
    queryset = LeaveEntry._base_manager.none()

    @requires_permission(LEAVE_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="leave_adjustments_create",
        request=AdjustmentInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(AdjustmentInput, request.data)
        worker = _ref(Worker, data["worker"], "worker")
        policy = _ref(LeavePolicy, data["policy"], "policy")
        try:
            with transaction.atomic():
                entry = ledger.adjust(
                    worker,
                    policy,
                    effective_date=data.get("effective_date") or _today(),
                    reason=data["reason"],
                    days=data["days"],
                    hours=data["hours"],
                    user=request.user,
                )
        except LeaveError as error:
            raise _guard(error) from error
        body = entry_body(entry)
        body["balance"] = balance_row(worker, policy, _today())
        return Response(body, status=status.HTTP_201_CREATED)


# ---- calendar ----------------------------------------------------------------------------------


class CalendarView(APIView):
    queryset = LeaveRequest._base_manager.none()

    @requires_permission(LEAVE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="leave_calendar",
        parameters=[
            OpenApiParameter("from", OpenApiTypes.DATE, required=True),
            OpenApiParameter("to", OpenApiTypes.DATE, required=True),
            OpenApiParameter("department", OpenApiTypes.UUID),
            OpenApiParameter("worker", OpenApiTypes.UUID),
            OpenApiParameter("status", OpenApiTypes.STR, description="Default submitted,approved"),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        start = _date(params.get("from"), "from")
        end = _date(params.get("to"), "to")
        if end < start or (end - start).days >= MAX_CALENDAR_DAYS:
            raise drf_errors(
                DjangoValidationError(
                    {
                        "to": DjangoValidationError(
                            _("Show at most %(days)s days, ending on or after the first day.")
                            % {"days": MAX_CALENDAR_DAYS},
                            code="leave.calendar.range",
                        )
                    }
                )
            )
        workers_qs = _employees()
        if params.get("department"):
            workers_qs = _in_department(workers_qs, params["department"], start)
        if params.get("worker"):
            workers_qs = workers_qs.filter(pk=_ref(Worker, params["worker"], "worker").pk)
        workers = list(workers_qs.distinct()[:MAX_LIMIT])
        statuses = [
            s for s in str(params.get("status") or "submitted,approved").split(",") if s in S.values
        ]
        entries = list(
            _requests()
            .filter(
                worker__in=workers,
                status__in=statuses,
                start_date__lte=end,
                end_date__gte=start,
            )
            .order_by("start_date", "id")
        )
        departments = _department_ids(workers, start)
        jurisdictions = sorted(
            {w.province_of_employment for w in workers}
            | ({FEDERAL} if any(e.policy.jurisdiction == FEDERAL for e in entries) else set())
        )
        holidays: list[dict[str, Any]] = []
        missing: list[str] = []
        organisation = workers[0].organisation if workers else None
        for where in jurisdictions:
            try:
                for h in holidays_between(start, end, where, organisation):
                    holidays.append(
                        {
                            "jurisdiction": where,
                            "code": h.code,
                            "name": h.name,
                            "name_fr": h.name_fr,
                            "date": h.date,
                            "observed_on": h.observed_on,
                        }
                    )
            except HolidayCalendarMissing as error:
                missing.append(f"{where} {error.year}")
        return Response(
            {
                "from": start,
                "to": end,
                "workers": [
                    {
                        **(_person(w) or {}),
                        "province": w.province_of_employment,
                        "department": departments.get(w.pk),
                    }
                    for w in workers
                ],
                "entries": [
                    {
                        "id": str(e.public_id),
                        "worker": str(e.worker.public_id),
                        "worker_name": e.worker.display_name,
                        "policy": _policy_ref(e.policy),
                        "start_date": e.start_date,
                        "end_date": e.end_date,
                        "starts_afternoon": e.starts_afternoon,
                        "ends_morning": e.ends_morning,
                        "days": _num(e.days),
                        "status": e.status,
                    }
                    for e in entries
                ],
                "holidays": holidays,
                "missing_calendars": missing,
            }
        )
