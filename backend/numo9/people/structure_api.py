"""Structure API (M-02-T08), under ``/api/v1/o/<org>/people/``.

- ``departments`` — ``GET`` every department (``archived=true`` adds archived ones) as a flat list
  with ``parent``, people and position counts (the tree editor builds the tree); ``POST``
  ``{code, name, parent, tracking_option}``;
- ``departments/<id>`` — ``GET``; ``PATCH`` (``parent`` moves it — loops refused — and the answer
  has ``previous_parent`` for Undo); ``DELETE`` archives it — 409 ``people.department.assigned``
  while people hold its positions (today or later) or it has live sub-departments
  (``people.department.has_children``);
- ``departments/<id>/restore`` — ``POST`` un-archives (Undo);
- ``positions`` — ``GET`` (``department``) / ``POST`` ``{title, department, fte, pay_grade_min,
  pay_grade_max}``; ``positions/<id>`` — ``GET`` / ``PATCH`` / ``DELETE`` (archive; 409
  ``people.position.assigned`` while held);
- ``assignments`` — ``GET`` (``worker`` → that worker's history; ``date`` → assignments in force)
  / ``POST`` ``{worker, position, manager, effective_from, primary}`` (``assignments.assign``:
  current primary closed the day before; overlaps, back-dating and manager loops refused);
  ``assignments/<id>`` — ``GET`` / ``DELETE`` (archive);
- ``org-chart?date=`` — the reporting tree on a date (today by default): one node per worker
  with a primary assignment in force — name, title, department, manager, secondary managers
  (dashed lines), profile URL — plus the tracking options.

Feature keys ``payroll.hr_core.read`` / ``.write``; permissions ``hr.worker.view`` / ``.edit``.
Another organisation's record is a 404.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q, QuerySet
from django.utils import timezone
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
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .assignments import assign, history
from .models import Department, Position, Worker, WorkerAssignment
from .permissions import WORKER_EDIT, WORKER_VIEW
from .structure import move
from .tracking import tracking_options

READ = "payroll.hr_core.read"
WRITE = "payroll.hr_core.write"


def _one(model: Any, public_id: Any, *, archived: bool = False) -> Any:
    try:
        rows = model.objects.filter(public_id=public_id)
        if not archived:
            rows = rows.filter(deleted_at__isnull=True)
        found = rows.first()
    except DjangoValidationError:
        found = None
    if found is None:
        raise NotFound
    return found


def _ref(model: Any, public_id: Any, field: str) -> Any:
    if public_id in (None, ""):
        return None
    try:
        found = model.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    except DjangoValidationError:
        found = None
    if found is None:
        raise drf_errors(
            DjangoValidationError(
                {field: DjangoValidationError(_("There's no such record."), code="invalid")}
            )
        )
    return found


def _conflict(code: str, detail: str) -> Response:
    return Response({"code": code, "detail": detail}, status=status.HTTP_409_CONFLICT)


def _today() -> dt.date:
    return timezone.localdate()


def held_from(today: dt.date) -> Q:
    """Assignments in force today or later (what blocks an archive)."""
    return Q(deleted_at__isnull=True) & (Q(effective_to__isnull=True) | Q(effective_to__gte=today))


# ---- output ------------------------------------------------------------------------------------


def department_body(row: Department, people: int = 0, positions: int = 0) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "code": row.code,
        "name": row.name,
        "parent": str(row.parent.public_id) if row.parent_id and row.parent else None,
        "tracking_option": row.tracking_option,
        "archived": row.deleted_at is not None,
        "people": people,
        "positions": positions,
    }


def position_body(row: Position, people: int = 0) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "title": row.title,
        "department": str(row.department.public_id),
        "department_code": row.department.code,
        "fte": f"{row.fte:.2f}",
        "pay_grade_min": None if row.pay_grade_min is None else f"{row.pay_grade_min:.2f}",
        "pay_grade_max": None if row.pay_grade_max is None else f"{row.pay_grade_max:.2f}",
        "archived": row.deleted_at is not None,
        "people": people,
    }


def _person(worker: Worker | None) -> dict[str, str] | None:
    if worker is None:
        return None
    return {"id": str(worker.public_id), "name": worker.display_name}


def assignment_body(row: WorkerAssignment) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "worker": _person(row.worker),
        "position": {
            "id": str(row.position.public_id),
            "title": row.position.title,
            "department": row.position.department.code,
            "department_name": row.position.department.name,
        },
        "manager": _person(row.manager),
        "primary": row.is_primary,
        "effective_from": row.effective_from,
        "effective_to": row.effective_to,
    }


# ---- input -------------------------------------------------------------------------------------


class DepartmentInput(serializers.Serializer[Any]):
    """``parent`` (a department id or null) is read by ``_department_data``: a serializer field
    can't be called ``parent`` (it is the serializer's own attribute)."""

    code = serializers.CharField(max_length=40, required=False)
    name = serializers.CharField(max_length=120, required=False)
    tracking_option = serializers.CharField(max_length=64, allow_blank=True, required=False)


def _department_data(raw: Any) -> dict[str, Any]:
    data = _valid(DepartmentInput, raw)
    if isinstance(raw, dict) and "parent" in raw:
        data["parent"] = raw["parent"]
    return data


class PositionInput(serializers.Serializer[Any]):
    title = serializers.CharField(max_length=120, required=False)
    department = serializers.UUIDField(required=False)
    fte = serializers.DecimalField(max_digits=6, decimal_places=2, required=False)
    pay_grade_min = serializers.DecimalField(
        max_digits=12, decimal_places=2, allow_null=True, required=False
    )
    pay_grade_max = serializers.DecimalField(
        max_digits=12, decimal_places=2, allow_null=True, required=False
    )


class AssignmentInput(serializers.Serializer[Any]):
    worker = serializers.UUIDField()
    position = serializers.UUIDField()
    manager = serializers.UUIDField(allow_null=True, required=False)
    effective_from = serializers.DateField()
    primary = serializers.BooleanField(default=True)


def _valid(serializer: type[serializers.Serializer[Any]], data: Any) -> dict[str, Any]:
    incoming = serializer(data=data)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def _save(row: Any) -> None:
    try:
        with transaction.atomic():
            row.full_clean()
            row.save()
    except DjangoValidationError as error:
        raise drf_errors(error) from error


def _counts() -> tuple[dict[int, int], dict[int, int]]:
    today = _today()
    people = dict(
        WorkerAssignment.objects.filter(
            held_from(today), effective_from__lte=today, is_primary=True
        )
        .values("position__department_id")
        .annotate(n=Count("worker", distinct=True))
        .values_list("position__department_id", "n")
    )
    positions = dict(
        Position.objects.filter(deleted_at__isnull=True)
        .values("department_id")
        .annotate(n=Count("id"))
        .values_list("department_id", "n")
    )
    return people, positions


# ---- departments -------------------------------------------------------------------------------


class DepartmentListView(APIView):
    queryset = Department._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_departments_list",
        parameters=[OpenApiParameter("archived", OpenApiTypes.BOOL)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        archived = str(request.query_params.get("archived", "")).lower() in ("1", "true")
        rows: QuerySet[Department] = Department.objects.select_related("parent")
        if not archived:
            rows = rows.filter(deleted_at__isnull=True)
        people, positions = _counts()
        return Response(
            {
                "results": [
                    department_body(d, people.get(d.pk, 0), positions.get(d.pk, 0))
                    for d in rows.order_by("code")
                ]
            }
        )

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_departments_create",
        request=DepartmentInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _department_data(request.data)
        row = Department(
            organisation=current_org(),
            code=data.get("code", ""),
            name=data.get("name", ""),
            tracking_option=data.get("tracking_option", ""),
            parent=_ref(Department, data.get("parent"), "parent"),
        )
        _save(row)
        return Response(department_body(row), status=status.HTTP_201_CREATED)


class DepartmentDetailView(APIView):
    queryset = Department._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="people_department_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(Department, public_id, archived=True)
        people, positions = _counts()
        return Response(department_body(row, people.get(row.pk, 0), positions.get(row.pk, 0)))

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_department_update",
        request=DepartmentInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(Department, public_id)
        data = _department_data(request.data)
        previous = row.parent
        for field in ("code", "name", "tracking_option"):
            if field in data:
                setattr(row, field, data[field])
        try:
            with transaction.atomic():
                if "parent" in data:
                    move(row, _ref(Department, data["parent"], "parent"))
                else:
                    row.full_clean()
                    row.save()
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        body = department_body(row)
        body["previous_parent"] = str(previous.public_id) if previous else None
        return Response(body)

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="people_department_archive", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(Department, public_id)
        if WorkerAssignment.objects.filter(held_from(_today()), position__department=row).exists():
            return _conflict(
                "people.department.assigned",
                _("People are assigned to %(department)s: reassign them first.")
                % {"department": row.name},
            )
        if Department.objects.filter(parent=row, deleted_at__isnull=True).exists():
            return _conflict(
                "people.department.has_children",
                _("%(department)s has sub-departments: move or archive them first.")
                % {"department": row.name},
            )
        row.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DepartmentRestoreView(APIView):
    queryset = Department._base_manager.none()

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="people_department_restore", responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(Department, public_id, archived=True)
        if row.deleted_at is not None:
            try:
                with transaction.atomic():
                    row.restore()
                    row.full_clean()
            except DjangoValidationError as error:
                raise drf_errors(error) from error
        return Response(department_body(row))


# ---- positions ---------------------------------------------------------------------------------


def _held_counts() -> dict[int, int]:
    today = _today()
    return dict(
        WorkerAssignment.objects.filter(held_from(today), effective_from__lte=today)
        .values("position_id")
        .annotate(n=Count("worker", distinct=True))
        .values_list("position_id", "n")
    )


class PositionListView(APIView):
    queryset = Position._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_positions_list",
        parameters=[OpenApiParameter("department", OpenApiTypes.UUID)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = Position.objects.filter(deleted_at__isnull=True).select_related("department")
        if department := request.query_params.get("department"):
            rows = rows.filter(department=_ref(Department, department, "department"))
        held = _held_counts()
        return Response(
            {"results": [position_body(p, held.get(p.pk, 0)) for p in rows.order_by("title")]}
        )

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_positions_create",
        request=PositionInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(PositionInput, request.data)
        department = _ref(Department, data.pop("department", None), "department")
        if department is None:
            raise drf_errors(
                DjangoValidationError(
                    {
                        "department": DjangoValidationError(
                            _("Choose a department."), code="required"
                        )
                    }
                )
            )
        row = Position(organisation=current_org(), department=department, **data)
        _save(row)
        return Response(position_body(row), status=status.HTTP_201_CREATED)


class PositionDetailView(APIView):
    queryset = Position._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="people_position_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(Position, public_id)
        return Response(position_body(row, _held_counts().get(row.pk, 0)))

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_position_update",
        request=PositionInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(Position, public_id)
        data = _valid(PositionInput, request.data)
        if "department" in data:
            row.department = _ref(Department, data.pop("department"), "department")
        for field, value in data.items():
            setattr(row, field, value)
        _save(row)
        return Response(position_body(row))

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="people_position_archive", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(Position, public_id)
        if WorkerAssignment.objects.filter(held_from(_today()), position=row).exists():
            return _conflict(
                "people.position.assigned",
                _("People hold %(position)s: reassign them first.") % {"position": row.title},
            )
        row.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---- assignments -------------------------------------------------------------------------------


class AssignmentListView(APIView):
    queryset = WorkerAssignment._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_assignments_list",
        parameters=[
            OpenApiParameter("worker", OpenApiTypes.UUID),
            OpenApiParameter("date", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        if params.get("worker"):
            rows = history(_ref(Worker, params["worker"], "worker"))
        else:
            day = _date(params.get("date"))
            rows = list(
                WorkerAssignment.objects.filter(held_from(day), effective_from__lte=day)
                .select_related("worker", "position", "position__department", "manager")
                .order_by("worker__legal_last_name", "-is_primary")
            )
        return Response({"results": [assignment_body(a) for a in rows]})

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_assignments_create",
        request=AssignmentInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(AssignmentInput, request.data)
        worker = _ref(Worker, data["worker"], "worker")
        position = _ref(Position, data["position"], "position")
        manager = _ref(Worker, data.get("manager"), "manager")
        try:
            row = assign(worker, position, manager, data["effective_from"], primary=data["primary"])
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        return Response(assignment_body(row), status=status.HTTP_201_CREATED)


class AssignmentDetailView(APIView):
    queryset = WorkerAssignment._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="people_assignment_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(assignment_body(_one(WorkerAssignment, public_id)))

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="people_assignment_archive", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        _one(WorkerAssignment, public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---- org chart ---------------------------------------------------------------------------------


def _date(raw: Any) -> dt.date:
    if not raw:
        return _today()
    try:
        return dt.date.fromisoformat(str(raw))
    except ValueError:
        raise drf_errors(
            DjangoValidationError(
                {"date": DjangoValidationError(_("Write the date as 2026-12-05."), code="invalid")}
            )
        ) from None


def org_chart(day: dt.date) -> list[dict[str, Any]]:
    rows = list(
        WorkerAssignment.objects.filter(held_from(day), effective_from__lte=day)
        .select_related("worker", "worker__organisation", "position", "position__department")
        .select_related("manager")
    )
    secondary: dict[int, list[str]] = {}
    for row in rows:
        if not row.is_primary and row.manager is not None:
            secondary.setdefault(row.worker_id, []).append(str(row.manager.public_id))
    nodes = []
    for row in rows:
        if not row.is_primary or row.worker.deleted_at is not None:
            continue
        worker = row.worker
        nodes.append(
            {
                "id": str(worker.public_id),
                "name": worker.display_name,
                "title": row.position.title,
                "department": row.position.department.code,
                "department_name": row.position.department.name,
                "manager": str(row.manager.public_id) if row.manager else None,
                "secondary_managers": secondary.get(worker.pk, []),
                "url": f"/o/{worker.organisation.public_id}/people/employees/{worker.public_id}",
            }
        )
    known = {n["id"] for n in nodes}
    missing = {
        row.manager.public_id: row.manager
        for row in rows
        if row.is_primary and row.manager is not None and str(row.manager.public_id) not in known
    }
    for manager in missing.values():  # a manager without a position that day: a root card
        nodes.append(
            {
                "id": str(manager.public_id),
                "name": manager.display_name,
                "title": "",
                "department": "",
                "department_name": "",
                "manager": None,
                "secondary_managers": [],
                "url": f"/o/{manager.organisation.public_id}/people/employees/{manager.public_id}",
            }
        )
    return sorted(nodes, key=lambda n: n["name"])


class OrgChartView(APIView):
    queryset = WorkerAssignment._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_org_chart",
        parameters=[OpenApiParameter("date", OpenApiTypes.DATE)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        day = _date(request.query_params.get("date"))
        return Response(
            {"date": day, "nodes": org_chart(day), "tracking_options": tracking_options()}
        )
