"""Timesheets API (J-02-T07), under ``/api/v1/o/<org>/``.

Feature keys ``accounting.project_time.read`` / ``.write`` / ``.approve`` (the plan's
``projects.time`` family; part of Accounting, gap #51 — a package without Accounting gets the 402
naming it). Permissions (``numo9.timesheets.permissions``): ``accounting.time.own`` (your own
time), ``.view`` (everyone's), ``.manage`` (others' time and people's rates), ``.approve``.

Reads are open to anyone in the organisation and **scoped by the rows**: without
``accounting.time.view`` (or ``.approve``) a person sees only their own entries — someone else's
entry is a 404.

- ``GET time-entries`` — ``from`` / ``to`` (dates), ``user`` (a person's id or ``me``),
  ``project``, ``status`` (comma-separated), ``billable``, ``q`` (person, project, task, notes),
  ``page`` / ``page_size`` (50, at most 500); totals of the selection (minutes, billable minutes,
  amount — the billable time's value —, cost) and counts per status (the other filters applied,
  not the status: the chips); each entry says ``can_edit`` / ``can_approve``;
- ``POST time-entries`` — ``project``, ``task``, ``date``, ``minutes`` or ``duration`` ("1:30",
  "1.5"…), ``billable``, ``notes``; ``user`` (someone else needs ``.manage``);
- ``GET`` / ``PATCH`` / ``DELETE time-entries/<id>`` — draft and rejected entries only
  (``timesheets.entry.not_editable``);
- ``PUT time-entries/cell`` — the week grid's cell: ``project``, ``task``, ``date``,
  ``billable``, ``minutes`` / ``duration`` — the cell's new total (J-02-T08);
- ``POST time-entries/submit`` (``ids``, or ``from`` / ``to`` for the person's whole week) ·
  ``/approve`` (``ids``) · ``/reject`` (``ids`` with ``reason``, or ``reasons`` per id) ·
  ``/unapprove`` (``ids``) — the workflow (J-02-T06); the answer lists what changed and, per
  entry left alone, why; nothing changed and something refused is a 400 with the first reason;
- ``GET time-entries/options`` — the open projects with their tasks (the grid and timer pickers);
- ``GET timer`` · ``POST timer/start`` (``project``, ``task``, ``billable``, ``notes``,
  ``time_zone``) · ``POST timer/stop`` (``minutes`` / ``duration`` to adjust, ``split``) ·
  ``DELETE timer`` (discard) — the person's own timer (J-02-T04);
- ``GET time-rates`` / ``PUT time-rates/<person>`` — people's default rate and cost rate
  (``.manage``).

Another organisation's entry, project or person is a 404. Refusals keep ``{field: [messages]}``
with the rule codes (``timesheets.…``), or ``{code, detail}``; a locked period is the 409
``lock.violation``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Q, QuerySet, Sum
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import AUTHENTICATED, requires_permission
from numo9.tenancy.context import current_org

from .duration import parse_duration
from .models import (
    EDITABLE_STATUSES,
    PersonRate,
    TimeEntry,
    TimeEntryStatus,
)
from .permissions import TIME_APPROVE, TIME_MANAGE, TIME_OWN, TIME_VIEW
from .workflow import Outcome, TimesheetRefused, authors

READ = "accounting.project_time.read"
WRITE = "accounting.project_time.write"
APPROVE = "accounting.project_time.approve"
PAGE_SIZE = 50
MAX_PAGE_SIZE = 500
MONEY = Decimal("0.01")


# ---- people and rows ---------------------------------------------------------------------------


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _pk(user: Any) -> int:
    return int(getattr(user, "pk", 0) or 0)


def _has(user: Any, key: str) -> bool:
    from numo9.rbac.resolver import has_perm

    organisation = current_org()
    return organisation is not None and has_perm(user, organisation, key)


def _member(user: Any) -> None:
    from numo9.tenancy.access import can_access

    organisation = current_org()
    if organisation is None or not can_access(user, organisation):
        raise NotFound


def sees_everyone(user: Any) -> bool:
    return _has(user, TIME_VIEW.key) or _has(user, TIME_APPROVE.key)


def visible_entries(user: Any) -> QuerySet[TimeEntry]:
    """Everyone's entries with ``.view`` / ``.approve``, else the person's own."""
    rows = TimeEntry.objects.filter(deleted_at__isnull=True)
    if sees_everyone(user):
        return rows
    return rows.filter(user_id=_pk(user))


def _entry(public_id: Any, user: Any) -> TimeEntry:
    found: TimeEntry | None = (
        visible_entries(user)
        .select_related("user", "project", "task", "organisation", "decided_by")
        .filter(public_id=public_id)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no such time entry."))
    return found


def may_edit(entry: TimeEntry, user: Any) -> bool:
    if entry.status not in EDITABLE_STATUSES:
        return False
    if entry.user_id == getattr(user, "pk", None):
        return _has(user, TIME_OWN.key)
    return _has(user, TIME_MANAGE.key)


def blocked(entry: TimeEntry, user: Any, approver: bool) -> str | None:
    """Why ``user`` can't approve the entry now (None: they can)."""
    if entry.status != TimeEntryStatus.SUBMITTED:
        return "status"
    if getattr(user, "pk", None) in authors(entry):
        return "self"
    if not approver:
        return "permission"
    return None


def _people(user: Any) -> dict[str, str] | None:
    return {"id": str(user.public_id), "name": user.name or user.email} if user else None


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value.quantize(MONEY)}"


def amount(entry: TimeEntry, rate: Decimal | None) -> Decimal | None:
    if rate is None or entry.minutes is None:
        return None
    return (Decimal(rate) * Decimal(entry.minutes) / Decimal(60)).quantize(MONEY)


def entry_body(entry: TimeEntry, user: Any, approver: bool | None = None) -> dict[str, Any]:
    if approver is None:
        approver = _has(user, TIME_APPROVE.key)
    task = entry.task if entry.task_id is not None else None
    why = blocked(entry, user, approver)
    return {
        "id": str(entry.public_id),
        "user": _people(entry.user),
        "project": {
            "id": str(entry.project.public_id),
            "code": entry.project.code,
            "name": entry.project.name,
        },
        "task": None if task is None else {"id": str(task.public_id), "name": task.name},
        "date": entry.date.isoformat(),
        "minutes": entry.minutes,
        "duration": entry.duration_text(),
        "billable": entry.billable,
        "notes": entry.notes,
        "rate": None if entry.rate is None else f"{entry.rate:.2f}",
        "cost_rate": None if entry.cost_rate is None else f"{entry.cost_rate:.2f}",
        "rate_source": entry.rate_source,
        "amount": _money(amount(entry, entry.rate)),
        "cost": _money(amount(entry, entry.cost_rate)),
        "status": entry.status,
        "status_label": entry.get_status_display(),
        "running": entry.is_running,
        "timer_started_at": entry.timer_started_at.isoformat() if entry.timer_started_at else None,
        "rejection_reason": entry.rejection_reason,
        "submitted_at": entry.submitted_at.isoformat() if entry.submitted_at else None,
        "decided_by": _people(entry.decided_by) if entry.decided_by_id else None,
        "decided_at": entry.decided_at.isoformat() if entry.decided_at else None,
        "can_edit": may_edit(entry, user),
        "can_approve": why is None,
        "blocked": why,
        # J-03-T08: the invoice a billed entry is on (the billed badge's link).
        "billed_on": billed_on(entry) if entry.status == TimeEntryStatus.BILLED else None,
    }


def billed_on(entry: TimeEntry) -> dict[str, str] | None:
    """``{id, number, url}`` of the invoice carrying the billed entry (its active link)."""
    from .models import BillableLink, BillableLinkStatus

    link = (
        BillableLink.objects.filter(time_entry=entry, status=BillableLinkStatus.ACTIVE)
        .select_related("invoice", "invoice__current_revision", "invoice__organisation")
        .first()
    )
    if link is None:
        return None
    invoice = link.invoice
    revision = invoice.current_revision if invoice.current_revision_id else None
    return {
        "id": str(invoice.public_id),
        "number": (revision.number_display if revision else "") or invoice.number or str(invoice),
        "url": f"/o/{invoice.organisation.public_id}/sales/invoices/{invoice.public_id}",
    }


# ---- refusals ----------------------------------------------------------------------------------


def refused(error: Exception) -> Response:
    """A rule's refusal as a 400: ``{field: [messages]}`` or ``{code, detail}``."""
    if isinstance(error, TimesheetRefused):
        return Response({"code": error.code, "detail": error.message}, status=400)
    if isinstance(error, DjangoValidationError) and hasattr(error, "error_dict"):
        raise drf_errors(error)
    messages = getattr(error, "messages", None) or [str(error)]
    code = getattr(error, "code", None)
    if code is None and isinstance(error, DjangoValidationError):
        code = next((e.code for e in error.error_list if e.code), None)
    return Response(
        {"code": code or "invalid", "detail": " ".join(str(m) for m in messages)},
        status=status.HTTP_400_BAD_REQUEST,
    )


# ---- payloads ----------------------------------------------------------------------------------


class EntrySerializer(serializers.Serializer[Any]):
    user = serializers.UUIDField(required=False)
    project = serializers.UUIDField(required=False)
    task = serializers.UUIDField(required=False, allow_null=True)
    date = serializers.DateField(required=False)
    minutes = serializers.IntegerField(required=False, min_value=0, max_value=100000)
    duration = serializers.CharField(required=False, allow_blank=True, max_length=20)
    billable = serializers.BooleanField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class CellSerializer(serializers.Serializer[Any]):
    user = serializers.UUIDField(required=False)
    project = serializers.UUIDField()
    task = serializers.UUIDField(required=False, allow_null=True)
    date = serializers.DateField()
    billable = serializers.BooleanField(default=True)
    minutes = serializers.IntegerField(required=False, min_value=0, max_value=100000)
    duration = serializers.CharField(required=False, allow_blank=True, max_length=20)


class IdsSerializer(serializers.Serializer[Any]):
    ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, max_length=MAX_PAGE_SIZE
    )
    reason = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    reasons = serializers.DictField(
        child=serializers.CharField(allow_blank=True, max_length=2000), required=False
    )
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)


class TimerStartSerializer(serializers.Serializer[Any]):
    project = serializers.UUIDField()
    task = serializers.UUIDField(required=False, allow_null=True)
    billable = serializers.BooleanField(default=True)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    time_zone = serializers.CharField(required=False, allow_blank=True, max_length=64)


class TimerStopSerializer(serializers.Serializer[Any]):
    minutes = serializers.IntegerField(required=False, min_value=1, max_value=24 * 60)
    duration = serializers.CharField(required=False, allow_blank=True, max_length=20)
    split = serializers.BooleanField(default=False)


class RateSerializer(serializers.Serializer[Any]):
    rate = serializers.DecimalField(
        max_digits=18, decimal_places=4, required=False, allow_null=True, min_value=Decimal(0)
    )
    cost_rate = serializers.DecimalField(
        max_digits=18, decimal_places=4, required=False, allow_null=True, min_value=Decimal(0)
    )


def _valid(serializer: type[serializers.Serializer[Any]], data: Any) -> dict[str, Any]:
    incoming = serializer(data=data)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def _minutes(values: dict[str, Any]) -> None:
    """``duration`` text → ``minutes`` (the grid's free entry, J-02-T08)."""
    text = values.pop("duration", None)
    if text is not None and "minutes" not in values:
        minutes = parse_duration(text)
        if minutes is None:
            raise ValidationError(
                {"duration": [_("Enter a time like 1:30 or 1.5 (hours), or 90m.")]}
            )
        values["minutes"] = minutes


def _project(ref: Any) -> Any:
    from numo9.projects.models import Project

    found = Project.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ValidationError({"project": [_("That project doesn't exist.")]})
    return found


def _task(project: Any, ref: Any) -> Any:
    if not ref:
        return None
    found = project.tasks.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ValidationError(
            {"task": [_("Choose a task of %(project)s.") % {"project": project.code}]}
        )
    return found


def _whose(values: dict[str, Any], user: Any) -> Any:
    """The person the time is for: oneself, or someone else with ``.manage``."""
    from numo9.accounts.models import User
    from numo9.tenancy.access import can_access

    ref = values.pop("user", None)
    if ref is None or ref == getattr(user, "public_id", None):
        return user
    if not _has(user, TIME_MANAGE.key):
        raise PermissionDenied(_("You can enter your own time only."))
    person = User.objects.filter(public_id=ref).first()
    organisation = current_org()
    if person is None or organisation is None or not can_access(person, organisation):
        raise ValidationError({"user": [_("That person isn't in this organisation.")]})
    return person


def _resolve(values: dict[str, Any], current: TimeEntry | None = None) -> dict[str, Any]:
    out = dict(values)
    if "project" in values:
        out["project"] = _project(values["project"])
    if "task" in values:
        project = out.get("project") or (current.project if current else None)
        if project is None:
            raise ValidationError({"project": [_("Choose the project first.")]})
        out["task"] = _task(project, values["task"])
    return out


def _sums(rows: QuerySet[TimeEntry]) -> dict[str, Any]:
    totals = rows.aggregate(
        all_minutes=Sum("minutes"), billable_minutes=Sum("minutes", filter=Q(billable=True))
    )
    value = Decimal(0)
    cost = Decimal(0)
    for minutes, rate, cost_rate, billable in rows.values_list(
        "minutes", "rate", "cost_rate", "billable"
    ):
        if minutes is None:
            continue
        if rate is not None and billable:
            value += Decimal(rate) * Decimal(minutes) / Decimal(60)
        if cost_rate is not None:
            cost += Decimal(cost_rate) * Decimal(minutes) / Decimal(60)
    return {
        "minutes": totals["all_minutes"] or 0,
        "billable_minutes": totals["billable_minutes"] or 0,
        "amount": _money(value),
        "cost": _money(cost),
    }


def _date(params: Any, name: str) -> dt.date | None:
    raw = params.get(name)
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({name: [_("Use a date like 2026-03-31.")]}) from None


LIST_PARAMETERS = [
    OpenApiParameter("from", OpenApiTypes.DATE),
    OpenApiParameter("to", OpenApiTypes.DATE),
    OpenApiParameter("user", OpenApiTypes.STR, description="A person's id, or me"),
    OpenApiParameter("project", OpenApiTypes.UUID),
    OpenApiParameter("status", OpenApiTypes.STR, description="Statuses, comma-separated"),
    OpenApiParameter("billable", OpenApiTypes.BOOL),
    OpenApiParameter("q", OpenApiTypes.STR, description="Person, project, task or notes"),
    OpenApiParameter("page", OpenApiTypes.INT),
    OpenApiParameter("page_size", OpenApiTypes.INT),
]


def filtered(request: Request, *, statuses_too: bool = True) -> QuerySet[TimeEntry]:
    """The visible entries matching the query; ``statuses_too=False`` leaves out the status filter
    (the counts per status of the chips)."""
    params = request.query_params
    rows = visible_entries(request.user)
    start, end = _date(params, "from"), _date(params, "to")
    if start:
        rows = rows.filter(date__gte=start)
    if end:
        rows = rows.filter(date__lte=end)
    who = params.get("user")
    if who == "me":
        rows = rows.filter(user_id=_pk(request.user))
    elif who:
        rows = rows.filter(user__public_id=who)
    if project := params.get("project"):
        rows = rows.filter(project__public_id=project)
    statuses = [s for s in (params.get("status") or "").split(",") if s]
    if any(s not in TimeEntryStatus.values for s in statuses):
        raise ValidationError({"status": [_("Unknown status.")]})
    if statuses and statuses_too:
        rows = rows.filter(status__in=statuses)
    if (billable := params.get("billable")) in ("true", "1", "false", "0"):
        rows = rows.filter(billable=billable in ("true", "1"))
    if text := (params.get("q") or "").strip():
        rows = rows.filter(
            Q(user__name__icontains=text)
            | Q(user__email__icontains=text)
            | Q(project__code__icontains=text)
            | Q(project__name__icontains=text)
            | Q(task__name__icontains=text)
            | Q(notes__icontains=text)
        )
    return rows


# ---- entries -----------------------------------------------------------------------------------


class TimeEntryListView(APIView):
    queryset = TimeEntry._base_manager.none()

    @requires_permission(AUTHENTICATED)  # own entries for everyone, all with .view (rows scoped)
    @requires_feature(READ)
    @extend_schema(
        operation_id="time_entries_list",
        parameters=LIST_PARAMETERS,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        _member(request.user)
        params = request.query_params
        rows = filtered(request)
        size_text = str(params.get("page_size") or PAGE_SIZE)
        size = min(MAX_PAGE_SIZE, max(1, int(size_text))) if size_text.isdigit() else PAGE_SIZE
        page_text = str(params.get("page") or "1")
        page = max(1, int(page_text)) if page_text.isdigit() else 1
        total = rows.count()
        every_status = filtered(request, statuses_too=False)
        counts = dict(
            every_status.values_list("status").annotate(n=Count("pk")).values_list("status", "n")
        )
        approver = _has(request.user, TIME_APPROVE.key)
        chunk = rows.select_related("user", "project", "task", "decided_by").order_by(
            "date", "user__name", "project__code", "pk"
        )[(page - 1) * size : page * size]
        return Response(
            {
                "count": total,
                "page": page,
                "pages": max(1, -(-total // size)),
                "page_size": size,
                "counts": {key: counts.get(key, 0) for key in TimeEntryStatus.values},
                "totals": _sums(rows),
                "can_view_all": sees_everyone(request.user),
                "can_approve": approver,
                "can_manage": _has(request.user, TIME_MANAGE.key),
                "results": [entry_body(e, request.user, approver) for e in chunk],
            }
        )

    @requires_permission(TIME_OWN.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="time_entries_create",
        request=EntrySerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .entries import create_entry

        values = _valid(EntrySerializer, request.data)
        _minutes(values)
        person = _whose(values, request.user)
        if "project" not in values or "date" not in values:
            raise ValidationError(
                {k: [_("This field is required.")] for k in ("project", "date") if k not in values}
            )
        try:
            made = create_entry(current_org(), _person(request.user), person, _resolve(values))
        except DjangoValidationError as error:
            return refused(error)
        return Response(entry_body(_entry(made.public_id, request.user), request.user), status=201)


class TimeEntryDetailView(APIView):
    queryset = TimeEntry._base_manager.none()

    @requires_permission(AUTHENTICATED)  # visible_entries: own, or all with .view
    @requires_feature(READ)
    @extend_schema(operation_id="time_entries_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        _member(request.user)
        return Response(entry_body(_entry(public_id, request.user), request.user))

    def _editable(self, request: Request, public_id: Any) -> TimeEntry:
        entry = _entry(public_id, request.user)
        own = entry.user_id == request.user.pk
        if not own and not _has(request.user, TIME_MANAGE.key):
            raise PermissionDenied(_("You can change your own time only."))
        return entry

    @requires_permission(TIME_OWN.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="time_entries_update",
        request=EntrySerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        from .entries import update_entry

        entry = self._editable(request, public_id)
        values = _valid(EntrySerializer, request.data)
        values.pop("user", None)
        _minutes(values)
        try:
            update_entry(entry, _resolve(values, entry))
        except DjangoValidationError as error:
            return refused(error)
        return Response(entry_body(_entry(public_id, request.user), request.user))

    @requires_permission(TIME_OWN.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="time_entries_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        from .entries import delete_entry

        entry = self._editable(request, public_id)
        try:
            delete_entry(entry)
        except DjangoValidationError as error:
            return refused(error)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TimeEntryCellView(APIView):
    queryset = TimeEntry._base_manager.none()

    @requires_permission(TIME_OWN.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="time_entries_cell",
        summary="Set a week-grid cell's total time",
        request=CellSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        from .entries import set_cell

        values = _valid(CellSerializer, request.data)
        _minutes(values)
        if "minutes" not in values:
            raise ValidationError({"minutes": [_("Enter the time, e.g. 1:30 or 1.5.")]})
        person = _whose(values, request.user)
        project = _project(values["project"])
        task = _task(project, values.get("task"))
        try:
            rows = set_cell(
                current_org(),
                _person(request.user),
                person,
                project=project,
                task=task,
                day=values["date"],
                billable=values["billable"],
                minutes=values["minutes"],
            )
        except DjangoValidationError as error:
            return refused(error)
        approver = _has(request.user, TIME_APPROVE.key)
        return Response(
            {
                "minutes": sum(e.minutes or 0 for e in rows),
                "entries": [entry_body(e, request.user, approver) for e in rows],
            }
        )


class TimeEntryOptionsView(APIView):
    queryset = TimeEntry._base_manager.none()

    @requires_permission(TIME_OWN.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="time_entries_options",
        summary="Open projects and their tasks, for the grid and the timer",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.projects.models import Project, ProjectStatus

        projects = (
            Project.objects.filter(
                deleted_at__isnull=True,
                status__in=(ProjectStatus.ACTIVE, ProjectStatus.ON_HOLD),
            )
            .select_related("contact")
            .prefetch_related("tasks")
            .order_by("code")
        )
        people = []
        if _has(request.user, TIME_MANAGE.key):
            from numo9.tenancy.models import OrganisationMember

            members = OrganisationMember.objects.filter(organisation=current_org()).select_related(
                "user"
            )
            people = [_people(m.user) for m in members.order_by("user__name")]
        return Response(
            {
                "projects": [
                    {
                        "id": str(p.public_id),
                        "code": p.code,
                        "name": p.name,
                        "status": p.status,
                        "customer": p.contact.display_name if p.contact_id else None,
                        "tasks": [
                            {"id": str(t.public_id), "name": t.name}
                            for t in sorted(p.tasks.all(), key=lambda t: (t.position, t.pk))
                            if t.deleted_at is None
                        ],
                    }
                    for p in projects
                ],
                "people": people,
                "me": _people(request.user),
            }
        )


# ---- workflow ----------------------------------------------------------------------------------


def _chosen(request: Request, values: dict[str, Any], own_only: bool) -> list[TimeEntry]:
    rows = visible_entries(request.user)
    if own_only:
        rows = rows.filter(user_id=_pk(request.user))
    ids = values.get("ids")
    if ids is not None:
        found = list(rows.filter(public_id__in=ids))
        if len(found) != len(set(ids)):
            raise NotFound(_("There's no such time entry."))
        return found
    start, end = values.get("date_from"), values.get("date_to")
    if start is None or end is None:
        raise ValidationError({"ids": [_("Choose the entries, or a week.")]})
    return list(rows.filter(date__gte=start, date__lte=end, user_id=_pk(request.user)))


def outcome_body(outcome: Outcome, request: Request, verb: str) -> Response:
    approver = _has(request.user, TIME_APPROVE.key)
    body = {
        verb: len(outcome.done),
        "minutes": sum(e.minutes or 0 for e in outcome.done),
        "entries": [
            entry_body(_entry(e.public_id, request.user), request.user, approver)
            for e in outcome.done
        ],
        "skipped": outcome.skipped,
    }
    if not outcome.done and outcome.skipped:
        first = outcome.skipped[0]
        return Response({**body, "code": first["code"], "detail": first["detail"]}, status=400)
    return Response(body)


class TimeEntrySubmitView(APIView):
    queryset = TimeEntry._base_manager.none()

    @requires_permission(TIME_OWN.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="time_entries_submit",
        request=IdsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .workflow import submit

        values = _valid(IdsSerializer, request.data)
        manage = _has(request.user, TIME_MANAGE.key)
        entries = _chosen(request, values, own_only=not manage)
        return outcome_body(submit(current_org(), entries, request.user), request, "submitted")


def _decision(request: Request, action: str) -> Response:
    from . import workflow

    values = _valid(IdsSerializer, request.data)
    if not values.get("ids"):
        raise ValidationError({"ids": [_("Choose the entries.")]})
    entries = _chosen(request, values, own_only=False)
    try:
        if action == "rejected":
            outcome = workflow.reject(
                current_org(),
                entries,
                request.user,
                values.get("reason", ""),
                values.get("reasons"),
            )
        else:
            run = workflow.approve if action == "approved" else workflow.unapprove
            outcome = run(current_org(), entries, request.user)
    except TimesheetRefused as error:
        return refused(error)
    return outcome_body(outcome, request, action)


class TimeEntryApproveView(APIView):
    queryset = TimeEntry._base_manager.none()

    @requires_permission(TIME_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="time_entries_approve",
        request=IdsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        return _decision(request, "approved")


class TimeEntryRejectView(APIView):
    queryset = TimeEntry._base_manager.none()

    @requires_permission(TIME_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="time_entries_reject",
        request=IdsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        return _decision(request, "rejected")


class TimeEntryUnapproveView(APIView):
    queryset = TimeEntry._base_manager.none()

    @requires_permission(TIME_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="time_entries_unapprove",
        request=IdsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        return _decision(request, "unapproved")


# ---- timer -------------------------------------------------------------------------------------


class TimerView(APIView):
    queryset = TimeEntry._base_manager.none()

    @requires_permission(TIME_OWN.key)
    @requires_feature(READ)
    @extend_schema(operation_id="timer_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        from .timer import running_timer, timer_state

        return Response({"timer": timer_state(running_timer(current_org(), request.user))})

    @requires_permission(TIME_OWN.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="timer_discard", responses={204: None})
    def delete(self, request: Request, org: Any) -> Response:
        from .timer import discard_timer

        if not discard_timer(current_org(), request.user):
            raise NotFound(_("No timer is running."))
        return Response(status=status.HTTP_204_NO_CONTENT)


class TimerStartView(APIView):
    queryset = TimeEntry._base_manager.none()

    @requires_permission(TIME_OWN.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="timer_start",
        request=TimerStartSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .timer import start_timer, timer_state

        values = _valid(TimerStartSerializer, request.data)
        project = _project(values["project"])
        try:
            timer, stopped = start_timer(
                current_org(),
                request.user,
                project,
                task=_task(project, values.get("task")),
                billable=values["billable"],
                notes=values.get("notes", ""),
                time_zone=values.get("time_zone", ""),
            )
        except DjangoValidationError as error:
            return refused(error)
        return Response(
            {
                "timer": timer_state(timer),
                "stopped": [entry_body(e, request.user) for e in stopped],
            },
            status=201,
        )


class TimerStopView(APIView):
    queryset = TimeEntry._base_manager.none()

    @requires_permission(TIME_OWN.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="timer_stop",
        request=TimerStopSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .timer import stop_timer

        values = _valid(TimerStopSerializer, request.data)
        _minutes(values)
        try:
            made = stop_timer(
                current_org(),
                request.user,
                minutes=values.get("minutes"),
                split=values["split"],
            )
        except DjangoValidationError as error:
            return refused(error)
        return Response({"entries": [entry_body(e, request.user) for e in made]})


# ---- people's rates ----------------------------------------------------------------------------


def rate_body(member: Any, rate: PersonRate | None) -> dict[str, Any]:
    return {
        "user": _people(member),
        "rate": None if rate is None or rate.rate is None else f"{rate.rate:.2f}",
        "cost_rate": None if rate is None or rate.cost_rate is None else f"{rate.cost_rate:.2f}",
    }


class TimeRateListView(APIView):
    queryset = PersonRate._base_manager.none()

    @requires_permission(TIME_MANAGE.key)
    @requires_feature(READ)
    @extend_schema(operation_id="time_rates_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        from numo9.tenancy.models import OrganisationMember

        rates = {r.user_id: r for r in PersonRate.objects.filter(deleted_at__isnull=True)}
        members = (
            OrganisationMember.objects.filter(organisation=current_org())
            .select_related("user")
            .order_by("user__name")
        )
        return Response({"results": [rate_body(m.user, rates.get(m.user_id)) for m in members]})


class TimeRateDetailView(APIView):
    queryset = PersonRate._base_manager.none()

    @requires_permission(TIME_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="time_rates_set",
        request=RateSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, user_public_id: Any) -> Response:
        from numo9.tenancy.models import OrganisationMember

        values = _valid(RateSerializer, request.data)
        member = (
            OrganisationMember.objects.filter(
                organisation=current_org(), user__public_id=user_public_id
            )
            .select_related("user")
            .first()
        )
        if member is None:
            raise NotFound(_("That person isn't in this organisation."))
        rate = PersonRate.objects.filter(user=member.user, deleted_at__isnull=True).first()
        if rate is None:
            rate = PersonRate(organisation=current_org(), user=member.user)
        for field in ("rate", "cost_rate"):
            if field in values:
                setattr(rate, field, values[field])
        try:
            rate.save()
        except DjangoValidationError as error:
            return refused(error)
        return Response(rate_body(member.user, rate))
