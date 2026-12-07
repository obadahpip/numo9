"""Staff tasks API (O-06-T07), under ``/api/v1/practice/`` (not organisation-scoped: practice
sweep).

Who sees what: a member sees the practice's own tasks (no organisation) and the tasks of the
organisations they may access (``engagements.served_organisations`` — the A-01 resolver read on
every request, so a revoked assignment hides that organisation's tasks at once). Anything else
answers 404, like an unknown id.

- ``GET  tasks?practice=…`` — filters ``staff`` (``me``, a member's user id or ``unassigned``),
  ``organisation``, ``group`` (a V-02 group and its sub-groups), ``status`` (repeatable),
  ``due`` (``overdue`` · ``today`` · ``week`` (the next 7 days) · ``none``), ``source``
  (repeatable), ``needs_reassignment=yes``, ``q`` (title, organisation, source label); done tasks
  are those completed in the last ``DONE_DAYS`` (30) days unless ``done=all``. Answer: the tasks
  (due date first), ``count``, ``counts`` per status and ``overdue``. "Today" is the
  organisation's date in its time zone (the practice tasks': the server's).
- ``POST tasks`` — ``{title, organisation?, assignee? (user id) | assign_to_me, due_date?,
  priority?, status?, description?, checklist?}`` (``practice.tasks.manage``); quick-add sends
  ``assign_to_me`` so the task lands in "My tasks".
- ``GET / PATCH / DELETE tasks/<id>`` — PATCH any of title, description, due_date, priority,
  checklist, ``status`` (a move) and ``assignee`` (user id or null — refused 400
  ``practice.task.assignee_no_access`` for someone without access); DELETE soft-deletes.
- ``GET tasks/assignees?organisation=`` — the members a task of that organisation (or a practice
  task) may be assigned to: the assignee picker. ``GET tasks/clients`` — the organisations the
  user works on with their time zones (quick-add's client picker and its date reading, O-06-T09).
- ``POST tasks/bulk-reassign`` — ``{tasks: [ids], assignee: user id | null, confirm: bool}``
  (``practice.tasks.reassign``, at most ``BULK_MAX``): the V-03 pattern — without ``confirm`` a
  preview, one line per task: ``change`` (before → after), ``no_change`` or ``skipped`` with its
  reason (``not_found``, ``done``, ``no_access``); with ``confirm`` the same lines applied **row
  by row** (each in its own transaction: one failure never rolls back the others) with the
  outcome ``changed`` / ``unchanged`` / ``skipped`` / ``failed`` and the totals.
"""

from __future__ import annotations

import datetime as dt
import uuid
import zoneinfo
from collections import Counter
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.rbac.drf import AUTHENTICATED, checks_practice_permission, requires_permission
from numo9.tenancy.models import Organisation, Practice, PracticeMember

from . import task_service
from .api_common import Refused, data, parse_uuid, practice_for, require
from .engagements import served_organisations
from .models import (
    DocumentRequest,
    Engagement,
    PracticeTask,
    TaskPriority,
    TaskSource,
    TaskStatus,
)
from .permissions import TASKS_MANAGE, TASKS_REASSIGN, TASKS_VIEW
from .services_api import PRACTICE_PARAM

READ, WRITE = "practice.tasks.read", "practice.tasks.write"
FEATURES = {"GET": READ, "POST": WRITE, "PATCH": WRITE, "DELETE": WRITE}
DONE_DAYS = 30
BULK_MAX = 500
DUE_FILTERS = ("overdue", "today", "week", "none")


# ---- scope and filters --------------------------------------------------------------------------


def visible_tasks(practice: Practice, user: Any) -> QuerySet[PracticeTask]:
    """The practice's live tasks the user may see: its own (no organisation) and those of the
    organisations the user may access."""
    served = served_organisations(practice, user).values("pk")
    return PracticeTask.objects.for_practice(practice).filter(
        Q(organisation__isnull=True) | Q(organisation__in=served), deleted_at__isnull=True
    )


def zone_of(organisation: Organisation | None) -> zoneinfo.ZoneInfo:
    name = getattr(organisation, "time_zone", "") or timezone.get_default_timezone_name()
    try:
        return zoneinfo.ZoneInfo(name)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return zoneinfo.ZoneInfo(timezone.get_default_timezone_name())


def today_in(organisation: Organisation | None, now: dt.datetime | None = None) -> dt.date:
    return (now or timezone.now()).astimezone(zone_of(organisation)).date()


def is_overdue(task: PracticeTask, now: dt.datetime | None = None) -> bool:
    return bool(
        task.status != TaskStatus.DONE
        and task.due_date is not None
        and task.due_date < today_in(task.organisation, now)
    )


def member_of(practice: Practice, user_id: Any) -> PracticeMember:
    found = (
        PracticeMember.objects.filter(practice=practice, user__public_id=parse_uuid(user_id))
        .select_related("user")
        .first()
    )
    if found is None:
        raise NotFound
    return found


def _due_q(wanted: str) -> Q:
    """Due filters on the server's date (± a day of time zone is settled per row below)."""
    today = timezone.localdate()
    if wanted == "none":
        return Q(due_date__isnull=True)
    if wanted == "overdue":
        return Q(due_date__lte=today) & ~Q(status=TaskStatus.DONE)
    if wanted == "today":
        return Q(due_date__gte=today - dt.timedelta(days=1), due_date__lte=today + dt.timedelta(1))
    return Q(due_date__gte=today - dt.timedelta(days=1), due_date__lte=today + dt.timedelta(8))


def _due_keep(task: PracticeTask, wanted: str, now: dt.datetime) -> bool:
    if wanted in ("", "none") or task.due_date is None:
        return True
    today = today_in(task.organisation, now)
    if wanted == "overdue":
        return is_overdue(task, now)
    if wanted == "today":
        return task.due_date == today
    return today <= task.due_date <= today + dt.timedelta(days=7)


def filtered(request: Request, practice: Practice) -> QuerySet[PracticeTask]:
    params = request.query_params
    rows = visible_tasks(practice, request.user)
    staff = params.get("staff")
    if staff == "me":
        rows = rows.filter(assignee__user_id=int(request.user.pk or 0))
    elif staff == "unassigned":
        rows = rows.filter(assignee__isnull=True)
    elif staff:
        rows = rows.filter(assignee=member_of(practice, staff))
    if params.get("organisation"):
        rows = rows.filter(organisation__public_id=parse_uuid(params["organisation"]))
    if params.get("group"):
        from numo9.workspace.models import OrgGroup, OrgGroupMembership

        group = OrgGroup.objects.filter(
            practice=practice, public_id=parse_uuid(params["group"])
        ).first()
        if group is None:
            raise NotFound
        rows = rows.filter(
            organisation__in=OrgGroupMembership.objects.filter(
                group__practice=practice, group__path__startswith=group.path
            ).values("organisation")
        )
    wanted = [s for s in params.getlist("status") if s in TaskStatus.values]
    if wanted:
        rows = rows.filter(status__in=wanted)
    sources = [s for s in params.getlist("source") if s in TaskSource.values]
    if sources:
        rows = rows.filter(source_type__in=sources)
    if params.get("needs_reassignment") == "yes":
        rows = rows.filter(needs_reassignment=True)
    due = params.get("due") or ""
    if due:
        if due not in DUE_FILTERS:
            raise Refused(_("Choose a valid due filter."), "practice.task.due_filter", "due")
        rows = rows.filter(_due_q(due))
    if params.get("done") != "all" and TaskStatus.DONE not in wanted:
        since = timezone.now() - dt.timedelta(days=DONE_DAYS)
        rows = rows.filter(~Q(status=TaskStatus.DONE) | Q(completed_at__gte=since))
    query = " ".join((params.get("q") or "").split())
    if query:
        rows = rows.filter(
            Q(title__icontains=query)
            | Q(organisation__name__icontains=query)
            | Q(source_label__icontains=query)
        )
    return rows


def listed(request: Request, practice: Practice) -> list[PracticeTask]:
    """The rows of the list, the per-row time-zone rules of ``due`` applied."""
    now = timezone.now()
    due = request.query_params.get("due") or ""
    rows = (
        filtered(request, practice)
        .select_related("organisation", "assignee__user", "practice")
        .order_by("due_date", "created_at", "pk")
    )
    return [row for row in rows if _due_keep(row, due, now)]


# ---- presentation -------------------------------------------------------------------------------


def _person(member: PracticeMember | None) -> dict[str, Any] | None:
    if member is None:
        return None
    return {"id": str(member.user.public_id), "name": member.user.name or member.user.email}


def source_links(practice: Practice, rows: list[PracticeTask]) -> dict[tuple[str, str], str]:
    """``(type, id) → href`` for the sources that still exist (a deleted source: no link)."""
    links: dict[tuple[str, str], str] = {}
    base = f"/p/{practice.public_id}"
    engagement_ids = {
        r.source_id.split(":")[1]: r.source_id
        for r in rows
        if r.source_type == TaskSource.ENGAGEMENT and r.source_id.count(":") >= 1
    }
    if engagement_ids:
        live = Engagement.objects.for_practice(practice).filter(
            public_id__in=list(engagement_ids), deleted_at__isnull=True
        )
        for public_id in live.values_list("public_id", flat=True):
            for row in rows:
                if row.source_id.startswith(f"engagement:{public_id}:"):
                    links[(row.source_type, row.source_id)] = f"{base}/engagements/{public_id}"
    request_ids = [r.source_id for r in rows if r.source_type == TaskSource.DOCUMENT_REQUEST]
    if request_ids:
        live_requests = DocumentRequest.objects.for_practice(practice).filter(
            public_id__in=request_ids, deleted_at__isnull=True
        )
        for public_id in live_requests.values_list("public_id", flat=True):
            links[(TaskSource.DOCUMENT_REQUEST, str(public_id))] = (
                f"{base}/document-requests/{public_id}"
            )
    deadline_ids = [r.source_id for r in rows if r.source_type == TaskSource.DEADLINE]
    if deadline_ids:
        from numo9.deadlines.models import Deadline

        found = Deadline.objects.unscoped(reason="O-06 task list: which deadline sources exist")
        for public_id in found.filter(
            public_id__in=deadline_ids, deleted_at__isnull=True
        ).values_list("public_id", flat=True):
            links[(TaskSource.DEADLINE, str(public_id))] = f"{base}/deadlines?deadline={public_id}"
    return links


def present(
    task: PracticeTask, links: dict[tuple[str, str], str], now: dt.datetime | None = None
) -> dict[str, Any]:
    organisation = task.organisation
    checklist = list(task.checklist or [])
    href = links.get((task.source_type, task.source_id))
    return {
        "id": str(task.public_id),
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "priority": task.priority,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "overdue": is_overdue(task, now),
        "organisation": {
            "id": str(organisation.public_id),
            "name": organisation.name,
            "time_zone": str(zone_of(organisation)),
        }
        if organisation is not None
        else None,
        "time_zone": str(zone_of(organisation)),
        "assignee": _person(task.assignee),
        "needs_reassignment": task.needs_reassignment,
        "source": {
            "type": task.source_type,
            "id": task.source_id,
            "label": task.source_label,
            "href": href,
            "exists": task.source_type == TaskSource.MANUAL or href is not None,
        },
        "checklist": checklist,
        "progress": {"done": sum(1 for i in checklist if i.get("done")), "total": len(checklist)},
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
        "created_at": task.created_at.isoformat(),
    }


def present_all(practice: Practice, rows: list[PracticeTask]) -> list[dict[str, Any]]:
    links = source_links(practice, rows)
    now = timezone.now()
    return [present(row, links, now) for row in rows]


# ---- serializers (OpenAPI + input) -------------------------------------------------------------


class TaskSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    title = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(choices=TaskStatus.choices)
    priority = serializers.ChoiceField(choices=TaskPriority.choices)
    due_date = serializers.DateField(allow_null=True)
    overdue = serializers.BooleanField()
    organisation = serializers.DictField(allow_null=True)
    time_zone = serializers.CharField()
    assignee = serializers.DictField(allow_null=True)
    needs_reassignment = serializers.BooleanField()
    source = serializers.DictField()  # type: ignore[assignment]  # the task's source (not Field.source)
    checklist = serializers.ListField(child=serializers.DictField())
    progress = serializers.DictField()
    completed_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()


class TaskListSerializer(serializers.Serializer[Any]):
    count = serializers.IntegerField()
    counts = serializers.DictField()
    overdue = serializers.IntegerField()
    tasks = TaskSerializer(many=True)


class TaskCreateSerializer(serializers.Serializer[Any]):
    practice = serializers.UUIDField(required=False)
    title = serializers.CharField(max_length=200)
    organisation = serializers.UUIDField(required=False, allow_null=True)
    assignee = serializers.UUIDField(required=False, allow_null=True)
    #: Quick-add (O-06-T09): the person adding the task takes it ("My tasks").
    assign_to_me = serializers.BooleanField(required=False, default=False)
    due_date = serializers.DateField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=TaskPriority.choices, required=False)
    status = serializers.ChoiceField(choices=TaskStatus.choices, required=False)
    description = serializers.CharField(required=False, allow_blank=True, max_length=5000)
    checklist = serializers.ListField(child=serializers.DictField(), required=False)


class TaskUpdateSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(required=False, max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, max_length=5000)
    due_date = serializers.DateField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=TaskPriority.choices, required=False)
    status = serializers.ChoiceField(choices=TaskStatus.choices, required=False)
    assignee = serializers.UUIDField(required=False, allow_null=True)
    checklist = serializers.ListField(child=serializers.DictField(), required=False)


class AssigneesSerializer(serializers.Serializer[Any]):
    assignees = serializers.ListField(child=serializers.DictField())


class BulkReassignSerializer(serializers.Serializer[Any]):
    practice = serializers.UUIDField(required=False)
    tasks = serializers.ListField(child=serializers.UUIDField(), min_length=1)
    assignee = serializers.UUIDField(allow_null=True)
    confirm = serializers.BooleanField(required=False, default=False)


class BulkAnswerSerializer(serializers.Serializer[Any]):
    confirmed = serializers.BooleanField()
    totals = serializers.DictField()
    lines = serializers.ListField(child=serializers.DictField())


LIST_PARAMS = [
    PRACTICE_PARAM,
    OpenApiParameter("staff", str),
    OpenApiParameter("organisation", str),
    OpenApiParameter("group", str),
    OpenApiParameter("status", str, many=True),
    OpenApiParameter("due", str, enum=list(DUE_FILTERS)),
    OpenApiParameter("source", str, many=True),
    OpenApiParameter("needs_reassignment", str, enum=["yes"]),
    OpenApiParameter("done", str, enum=["all"]),
    OpenApiParameter("q", str),
]


# ---- helpers ------------------------------------------------------------------------------------


def _row(request: Request, task_id: Any, permission: Any) -> PracticeTask:
    practice = practice_for(request, permission)
    found = (
        visible_tasks(practice, request.user)
        .filter(public_id=parse_uuid(task_id))
        .select_related("organisation", "assignee__user", "practice")
        .first()
    )
    if found is None:
        raise NotFound  # unknown, another practice's, or a client the user doesn't work on
    return found


def _raise(error: ValidationError, field: str = "non_field_errors") -> None:
    if hasattr(error, "error_dict"):
        name, items = next(iter(error.error_dict.items()))
        raise Refused(items[0].messages[0], items[0].code or "invalid", name)
    raise Refused(error.messages[0], error.code or "invalid", field)


def _assignee(practice: Practice, user_id: Any) -> PracticeMember | None:
    if user_id is None:
        return None
    found = (
        PracticeMember.objects.filter(practice=practice, user__public_id=user_id)
        .select_related("user")
        .first()
    )
    if found is None:
        raise Refused(_("Choose a member of the practice."), "practice.task.assignee", "assignee")
    return found


def one(task: PracticeTask) -> dict[str, Any]:
    return present(task, source_links(task.practice, [task]))


# ---- views --------------------------------------------------------------------------------------


class TaskListView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.tasks.view (checked here)
    @checks_practice_permission(TASKS_VIEW.key)
    @extend_schema(
        operation_id="practice_tasks_list",
        summary="Staff tasks of the practice and of the clients the user works on",
        parameters=LIST_PARAMS,
        responses=TaskListSerializer,
    )
    def get(self, request: Request) -> Response:
        practice = practice_for(request, TASKS_VIEW)
        rows = listed(request, practice)
        shown = present_all(practice, rows)
        counts = Counter(item["status"] for item in shown)
        return Response(
            {
                "count": len(shown),
                "counts": {s: counts.get(s, 0) for s in TaskStatus.values},
                "overdue": sum(1 for item in shown if item["overdue"]),
                "tasks": shown,
            }
        )

    @requires_permission(AUTHENTICATED)  # practice.tasks.manage (checked here)
    @checks_practice_permission(TASKS_MANAGE.key)
    @extend_schema(
        operation_id="practice_tasks_create",
        summary="Create a staff task",
        request=TaskCreateSerializer,
        responses={201: TaskSerializer},
    )
    def post(self, request: Request) -> Response:
        practice = practice_for(request, TASKS_MANAGE)
        payload = TaskCreateSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        organisation = None
        if values.get("organisation"):
            organisation = (
                served_organisations(practice, request.user)
                .filter(public_id=values["organisation"])
                .first()
            )
            if organisation is None:
                raise Refused(
                    _("Choose an organisation this practice serves and you're assigned to."),
                    "practice.task.not_served",
                    "organisation",
                )
        try:
            task = task_service.create_task(
                practice,
                title=values["title"],
                user=request.user,
                organisation=organisation,
                assignee=_assignee(
                    practice,
                    request.user.public_id  # type: ignore[union-attr]
                    if values.get("assign_to_me")
                    else values.get("assignee"),
                ),
                description=values.get("description") or "",
                due_date=values.get("due_date"),
                priority=values.get("priority") or TaskPriority.NORMAL,
                status=values.get("status") or TaskStatus.TODO,
                checklist=values.get("checklist"),
            )
        except ValidationError as error:
            _raise(error)
        return Response(one(task), status=status.HTTP_201_CREATED)


class TaskDetailView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.tasks.view (checked here)
    @checks_practice_permission(TASKS_VIEW.key)
    @extend_schema(
        operation_id="practice_tasks_detail",
        summary="One staff task",
        parameters=[PRACTICE_PARAM],
        responses=TaskSerializer,
    )
    def get(self, request: Request, task_id: uuid.UUID) -> Response:
        return Response(one(_row(request, task_id, TASKS_VIEW)))

    @requires_permission(AUTHENTICATED)  # practice.tasks.manage (checked here)
    @checks_practice_permission(TASKS_MANAGE.key)
    @extend_schema(
        operation_id="practice_tasks_update",
        summary="Change, move or assign a staff task",
        parameters=[PRACTICE_PARAM],
        request=TaskUpdateSerializer,
        responses=TaskSerializer,
    )
    def patch(self, request: Request, task_id: uuid.UUID) -> Response:
        task = _row(request, task_id, TASKS_MANAGE)
        payload = TaskUpdateSerializer(data=data(request), partial=True)
        payload.is_valid(raise_exception=True)
        values = dict(payload.validated_data)
        try:
            with transaction.atomic():
                fields = {k: values[k] for k in task_service.EDITABLE if k in values}
                if fields:
                    task_service.update(task, user=request.user, **fields)
                if "assignee" in values:
                    task_service.assign(
                        task, _assignee(task.practice, values["assignee"]), user=request.user
                    )
                if "status" in values:
                    task_service.move(task, values["status"], user=request.user)
        except ValidationError as error:
            _raise(error)
        return Response(one(task))

    @requires_permission(AUTHENTICATED)  # practice.tasks.manage (checked here)
    @checks_practice_permission(TASKS_MANAGE.key)
    @extend_schema(
        operation_id="practice_tasks_delete",
        summary="Delete a staff task",
        parameters=[PRACTICE_PARAM],
        responses={204: None},
    )
    def delete(self, request: Request, task_id: uuid.UUID) -> Response:
        task = _row(request, task_id, TASKS_MANAGE)
        with transaction.atomic():
            task.soft_delete()
            task_service.audit("deleted", task, user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TaskAssigneesView(APIView):
    required_feature = {"GET": READ}

    @requires_permission(AUTHENTICATED)  # practice.tasks.view (checked here)
    @checks_practice_permission(TASKS_VIEW.key)
    @extend_schema(
        operation_id="practice_tasks_assignees",
        summary="Members a task of the organisation (or a practice task) may be assigned to",
        parameters=[PRACTICE_PARAM, OpenApiParameter("organisation", str)],
        responses=AssigneesSerializer,
    )
    def get(self, request: Request) -> Response:
        practice = practice_for(request, TASKS_VIEW)
        organisation = None
        if request.query_params.get("organisation"):
            organisation = (
                served_organisations(practice, request.user)
                .filter(public_id=parse_uuid(request.query_params["organisation"]))
                .first()
            )
            if organisation is None:
                raise NotFound
        members = (
            PracticeMember.objects.filter(practice=practice, suspended_at__isnull=True)
            .select_related("user")
            .order_by("user__name", "user__email")
        )
        return Response(
            {
                "assignees": [
                    {**(_person(m) or {}), "role": m.role}
                    for m in members
                    if task_service.may_assign(m, practice, organisation)
                ]
            }
        )


class ClientsSerializer(serializers.Serializer[Any]):
    clients = serializers.ListField(child=serializers.DictField())


class TaskClientsView(APIView):
    required_feature = {"GET": READ}

    @requires_permission(AUTHENTICATED)  # practice.tasks.view (checked here)
    @checks_practice_permission(TASKS_VIEW.key)
    @extend_schema(
        operation_id="practice_tasks_clients",
        summary="The clients the user works on, with their time zones (quick-add, filters)",
        parameters=[PRACTICE_PARAM],
        responses=ClientsSerializer,
    )
    def get(self, request: Request) -> Response:
        practice = practice_for(request, TASKS_VIEW)
        rows = served_organisations(practice, request.user).order_by("name")
        return Response(
            {
                "clients": [
                    {"id": str(o.public_id), "name": o.name, "time_zone": str(zone_of(o))}
                    for o in rows
                ]
            }
        )


# ---- bulk reassign (V-03 pattern) --------------------------------------------------------------


def _line(task: PracticeTask | None, task_id: str, kind: str, **extra: Any) -> dict[str, Any]:
    return {
        "task": task_id,
        "title": task.title if task is not None else "",
        "organisation": task.organisation.name if task is not None and task.organisation else None,
        "outcome": kind,
        **extra,
    }


SKIP_TEXT = {
    "not_found": lambda: _("This task doesn't exist or you can't see it."),
    "done": lambda: _("The task is done: it isn't reassigned."),
    "no_access": lambda: _("The new assignee can't access this task's organisation."),
}


def plan(
    practice: Practice, user: Any, ids: list[str], member: PracticeMember | None
) -> list[tuple[str, PracticeTask | None, str]]:
    """``(id, task, kind)`` per selected id, in the selection's order: ``change`` ·
    ``no_change`` · ``skipped:<reason>``."""
    rows = {
        str(t.public_id): t
        for t in visible_tasks(practice, user)
        .filter(public_id__in=ids)
        .select_related("organisation", "assignee__user", "practice")
    }
    out: list[tuple[str, PracticeTask | None, str]] = []
    for task_id in dict.fromkeys(ids):
        task = rows.get(task_id)
        if task is None:
            out.append((task_id, None, "skipped:not_found"))
        elif task.status == TaskStatus.DONE:
            out.append((task_id, task, "skipped:done"))
        elif not task_service.may_assign(member, practice, task.organisation):
            out.append((task_id, task, "skipped:no_access"))
        elif task.assignee_id == (member.pk if member else None) and not task.needs_reassignment:
            out.append((task_id, task, "no_change"))
        else:
            out.append((task_id, task, "change"))
    return out


class TaskBulkReassignView(APIView):
    required_feature = {"POST": WRITE}

    @requires_permission(AUTHENTICATED)  # practice.tasks.reassign (checked here)
    @checks_practice_permission(TASKS_REASSIGN.key)
    @extend_schema(
        operation_id="practice_tasks_bulk_reassign",
        summary="Reassign many tasks: preview, then confirm (one result per task)",
        request=BulkReassignSerializer,
        responses=BulkAnswerSerializer,
    )
    def post(self, request: Request) -> Response:
        practice = practice_for(request, TASKS_REASSIGN)
        require(request, practice, TASKS_MANAGE)
        payload = BulkReassignSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        ids = [str(i) for i in values["tasks"]]
        if len(set(ids)) > BULK_MAX:
            raise Refused(
                _("Select at most %(max)d tasks.") % {"max": BULK_MAX},
                "practice.task.bulk_max",
                "tasks",
            )
        member = _assignee(practice, values.get("assignee"))
        if member is not None and member.suspended_at is not None:
            raise Refused(
                _("Choose an active member of the practice."), "practice.task.assignee", "assignee"
            )
        after = _person(member)
        lines: list[dict[str, Any]] = []
        totals: Counter[str] = Counter()
        for task_id, task, kind in plan(practice, request.user, ids, member):
            before = _person(task.assignee) if task is not None else None
            if kind.startswith("skipped:"):
                reason = kind.split(":", 1)[1]
                lines.append(
                    _line(task, task_id, "skipped", reason=reason, detail=str(SKIP_TEXT[reason]()))
                )
                totals["skipped"] += 1
                continue
            if not values.get("confirm"):
                lines.append(_line(task, task_id, kind, before=before, after=after))
                totals[kind] += 1
                continue
            if kind == "no_change":
                lines.append(_line(task, task_id, "unchanged", before=before, after=after))
                totals["unchanged"] += 1
                continue
            assert task is not None  # noqa: S101 — "change" lines always carry their task
            try:
                with transaction.atomic():
                    locked = PracticeTask.objects.for_practice(practice).select_for_update(
                        of=("self",)
                    )
                    row = locked.select_related("organisation", "practice").get(pk=task.pk)
                    task_service.assign(row, member, user=request.user)
                    task_service.audit("bulk_reassigned", row, user=request.user)
                lines.append(_line(task, task_id, "changed", before=before, after=after))
                totals["changed"] += 1
            except Exception as error:  # noqa: BLE001 — one row's failure is that row's outcome
                detail = error.messages[0] if isinstance(error, ValidationError) else ""
                lines.append(
                    _line(
                        task,
                        task_id,
                        "failed",
                        reason="error",
                        detail=str(
                            detail or _("Something went wrong with this task. Nothing was changed.")
                        ),
                    )
                )
                totals["failed"] += 1
        return Response(
            {"confirmed": bool(values.get("confirm")), "totals": dict(totals), "lines": lines}
        )
