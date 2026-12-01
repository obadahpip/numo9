"""Projects API (J-01-T07), under ``/api/v1/o/<org>/``.

- ``projects`` — ``GET`` the list (``status`` — one or more, comma-separated, default every status
  but archived; ``q`` — code, name or customer; ``contact``), each project with its whole-life
  figures (revenue, cost, margin, margin %, health) and the counts per status for the chips;
  ``POST`` a project;
- ``projects/<id>`` — ``GET`` (with tasks), ``PATCH`` (any field; ``status`` completes, reopens or
  archives), ``DELETE`` (only a project no line uses: one with lines is archived instead —
  409 ``projects.project.in_use``);
- ``projects/<id>/pnl`` — ``from`` / ``to`` (dates, optional): the P&L of the range (J-01-T05)
  with the budget, the remaining cost budget, the margin health and, for the header, the actual
  figures of the whole life;
- ``projects/<id>/lines`` — ``kind`` (``revenue`` / ``cost``), ``from``, ``to``, ``page``: the
  lines behind a figure, 50 a page, each with its source document link; ``total`` = the figure;
- ``projects/<id>/tasks`` — ``GET`` / ``POST``; ``projects/<id>/tasks/<task>`` — ``PATCH`` /
  ``DELETE`` (soft).

Feature keys ``accounting.projects.read`` / ``.write`` — projects are part of the Accounting
product (gap #51): a package without Accounting gets the 402 naming it. Permissions
``accounting.projects.view`` / ``.manage``. Another organisation's project is a 404. Refusals
keep ``{field: [messages]}`` with the rule codes of the models (``projects.…``).
"""

from __future__ import annotations

import datetime as dt
import math
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Q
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
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .models import Project, ProjectStatus, ProjectTask
from .permissions import PROJECTS_MANAGE, PROJECTS_VIEW
from .pnl import (
    KINDS,
    TIME_COST_SOURCES,
    ProjectPnl,
    health,
    project_lines,
    project_pnl,
    project_pnls,
)

READ = "accounting.projects.read"
WRITE = "accounting.projects.write"
PAGE_SIZE = 50


def _saved(record: Any) -> Any:
    try:
        record.save()
    except DjangoValidationError as error:
        raise drf_errors(error) from None
    return record


def _project(public_id: Any) -> Project:
    found: Project | None = (
        Project.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("contact")
        .first()
    )
    if found is None:
        raise NotFound(_("There's no such project."))
    return found


def _money(value: Any) -> str | None:
    return None if value is None else f"{Decimal(value):.2f}"


def _date(params: Any, name: str) -> dt.date | None:
    raw = params.get(name)
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({name: [_("Use a date like 2026-03-31.")]}) from None


def task_body(task: ProjectTask) -> dict[str, Any]:
    value = (
        task.estimate_hours * task.rate
        if task.estimate_hours is not None and task.rate is not None
        else None
    )
    return {
        "id": str(task.public_id),
        "name": task.name,
        "estimate_hours": None if task.estimate_hours is None else f"{task.estimate_hours:.2f}",
        "rate": None if task.rate is None else f"{task.rate:.4f}",
        "estimate_value": _money(value),
        "position": task.position,
    }


def figures(project: Project, pnl: ProjectPnl) -> dict[str, Any]:
    return {**pnl.as_dict(), "health": health(pnl.margin_pct, project.target_margin_pct)}


def project_body(project: Project, pnl: ProjectPnl | None = None) -> dict[str, Any]:
    contact = project.contact
    body = {
        "id": str(project.public_id),
        "code": project.code,
        "name": project.name,
        "description": project.description,
        "customer": {"id": str(contact.public_id), "name": contact.display_name}
        if contact is not None
        else None,
        "status": project.status,
        "status_label": str(ProjectStatus(project.status).label),
        "start_date": project.start_date,
        "end_date": project.end_date,
        "budget_revenue": _money(project.budget_revenue),
        "budget_cost": _money(project.budget_cost),
        "target_margin_pct": None
        if project.target_margin_pct is None
        else f"{project.target_margin_pct:.2f}",
        "hourly_rate": None if project.hourly_rate is None else f"{project.hourly_rate:.4f}",
        "url": f"/o/{project.organisation.public_id}/projects/{project.public_id}",
        "updated_at": project.updated_at,
    }
    if pnl is not None:
        body["actual"] = figures(project, pnl)
    return body


class ProjectSerializer(serializers.Serializer[Any]):
    code = serializers.CharField(max_length=20, required=False)
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    customer = serializers.UUIDField(required=False, allow_null=True)
    status = serializers.ChoiceField(choices=ProjectStatus.choices, required=False)
    start_date = serializers.DateField(required=False, allow_null=True)
    end_date = serializers.DateField(required=False, allow_null=True)
    budget_revenue = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    budget_cost = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    target_margin_pct = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True
    )
    hourly_rate = serializers.DecimalField(
        max_digits=18, decimal_places=4, required=False, allow_null=True
    )


class TaskSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    estimate_hours = serializers.DecimalField(
        max_digits=9, decimal_places=2, required=False, allow_null=True
    )
    rate = serializers.DecimalField(
        max_digits=18, decimal_places=4, required=False, allow_null=True
    )
    position = serializers.IntegerField(min_value=0, required=False)


def _valid(serializer: type[serializers.Serializer[Any]], data: Any, partial: bool) -> Any:
    incoming = serializer(data=data, partial=partial)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def _apply(project: Project, data: dict[str, Any]) -> Project:
    from numo9.contacts.models import Contact

    for field in (
        "code",
        "name",
        "description",
        "status",
        "start_date",
        "end_date",
        "budget_revenue",
        "budget_cost",
        "target_margin_pct",
        "hourly_rate",
    ):
        if field in data:
            setattr(project, field, data[field])
    if "customer" in data:
        ref = data["customer"]
        contact = (
            Contact.objects.filter(public_id=ref, deleted_at__isnull=True).first() if ref else None
        )
        if ref and contact is None:
            raise ValidationError({"customer": [_("That customer doesn't exist.")]})
        project.contact = contact
    return _saved(project)  # type: ignore[no-any-return]


LIST_PARAMETERS = [
    OpenApiParameter("status", OpenApiTypes.STR, description="Statuses, comma-separated"),
    OpenApiParameter("q", OpenApiTypes.STR, description="Code, name or customer"),
    OpenApiParameter("contact", OpenApiTypes.UUID, description="The customer's projects"),
]


class ProjectListView(APIView):
    queryset = Project._base_manager.none()

    @requires_permission(PROJECTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="projects_list",
        parameters=LIST_PARAMETERS,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        live = Project.objects.filter(deleted_at__isnull=True)
        rows = live.select_related("contact", "organisation")
        statuses = [s for s in (params.get("status") or "").split(",") if s]
        if any(s not in ProjectStatus.values for s in statuses):
            raise ValidationError({"status": [_("Unknown status.")]})
        if statuses:
            rows = rows.filter(status__in=statuses)
        else:
            rows = rows.exclude(status=ProjectStatus.ARCHIVED)
        if text := (params.get("q") or "").strip():
            rows = rows.filter(
                Q(code__icontains=text)
                | Q(name__icontains=text)
                | Q(contact__display_name__icontains=text)
            )
        if contact := params.get("contact"):
            rows = rows.filter(contact__public_id=contact)
        projects = list(rows.order_by("code"))
        pnls = project_pnls([p.pk for p in projects]) if projects else {}
        counts = dict(live.values_list("status").annotate(n=Count("pk")).values_list("status", "n"))
        return Response(
            {
                "results": [project_body(p, pnls[p.pk]) for p in projects],
                "count": len(projects),
                "counts": {value: counts.get(value, 0) for value in ProjectStatus.values},
            }
        )

    @requires_permission(PROJECTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="projects_create",
        request=ProjectSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(ProjectSerializer, request.data, partial=False)
        person = request.user if request.user.is_authenticated else None
        project = _apply(Project(organisation=current_org(), created_by=person), data)
        return Response(project_body(project, project_pnl(project)), status=201)


def _in_use(project: Project) -> bool:
    from numo9.ledger.models import JournalLine
    from numo9.purchases.models import (
        BillLine,
        ExpenseClaimLine,
        PurchaseOrderLine,
        RecurringBillLine,
        SupplierCreditLine,
    )
    from numo9.sales.models import CreditNoteLine, InvoiceLine, QuoteLine, RecurringInvoiceLine

    models: tuple[Any, ...] = (
        JournalLine,
        InvoiceLine,
        CreditNoteLine,
        QuoteLine,
        RecurringInvoiceLine,
        BillLine,
        SupplierCreditLine,
        PurchaseOrderLine,
        RecurringBillLine,
        ExpenseClaimLine,
    )
    return any(model.objects.filter(project=project).exists() for model in models)


class ProjectDetailView(APIView):
    queryset = Project._base_manager.none()

    @requires_permission(PROJECTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="projects_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        project = _project(public_id)
        body = project_body(project, project_pnl(project))
        tasks = project.tasks.filter(deleted_at__isnull=True).order_by("position", "pk")
        body["tasks"] = [task_body(t) for t in tasks]
        return Response(body)

    @requires_permission(PROJECTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="projects_update",
        request=ProjectSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        data = _valid(ProjectSerializer, request.data, partial=True)
        project = _apply(_project(public_id), data)
        return Response(project_body(project, project_pnl(project)))

    @requires_permission(PROJECTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="projects_delete", responses={204: None, 409: OpenApiTypes.OBJECT})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        project = _project(public_id)
        if _in_use(project):
            return Response(
                {
                    "code": "projects.project.in_use",
                    "detail": _(
                        "%(project)s is used on transaction lines, so it can't be deleted. "
                        "Archive it instead: it stays on its lines and reports."
                    )
                    % {"project": project.code},
                },
                status=status.HTTP_409_CONFLICT,
            )
        project.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _range(params: Any) -> tuple[dt.date | None, dt.date | None]:
    start, end = _date(params, "from"), _date(params, "to")
    if start and end and end < start:
        raise ValidationError({"to": [_("The end of the range is before its start.")]})
    return start, end


RANGE_PARAMETERS = [
    OpenApiParameter("from", OpenApiTypes.DATE, description="First date (default: the start)"),
    OpenApiParameter("to", OpenApiTypes.DATE, description="Last date (default: today and after)"),
]


class ProjectPnlView(APIView):
    queryset = Project._base_manager.none()

    @requires_permission(PROJECTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="projects_pnl",
        summary="A project's P&L for a date range, with its budget",
        parameters=RANGE_PARAMETERS,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        project = _project(public_id)
        start, end = _range(request.query_params)
        ranged = project_pnl(project, date_from=start, date_to=end)
        life = project_pnl(project)
        budget_margin = project.budget_revenue - project.budget_cost
        return Response(
            {
                "project": {"id": str(project.public_id), "code": project.code},
                "from": start,
                "to": end,
                "pnl": figures(project, ranged),
                "life": figures(project, life),
                "budget": {
                    "revenue": _money(project.budget_revenue),
                    "cost": _money(project.budget_cost),
                    "margin": _money(budget_margin),
                    "remaining_cost": _money(project.budget_cost - life.cost),
                    "remaining_revenue": _money(project.budget_revenue - life.revenue),
                },
                "target_margin_pct": None
                if project.target_margin_pct is None
                else f"{project.target_margin_pct:.2f}",
                "time_cost_available": bool(TIME_COST_SOURCES),  # J-02 registers its source
            }
        )


class ProjectLinesView(APIView):
    queryset = Project._base_manager.none()

    @requires_permission(PROJECTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="projects_lines",
        summary="The lines behind a project figure, with their source documents",
        parameters=[
            OpenApiParameter("kind", OpenApiTypes.STR, description="revenue or cost"),
            *RANGE_PARAMETERS,
            OpenApiParameter("page", OpenApiTypes.INT),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.ledger.sequence import format_journal_number
        from numo9.reports.drill import source_link

        project = _project(public_id)
        params = request.query_params
        kind = params.get("kind") or "cost"
        if kind not in KINDS:
            raise ValidationError({"kind": [_("Use revenue or cost.")]})
        page_text = params.get("page") or "1"
        if not page_text.isdigit():
            raise ValidationError({"page": [_("Use a whole number.")]})
        start, end = _range(params)
        total, rows = project_lines(project, kind, date_from=start, date_to=end)
        count = rows.count()
        pages = max(1, math.ceil(count / PAGE_SIZE))
        page = int(page_text)
        if not 1 <= page <= pages:
            raise NotFound(_("There's no such page."))
        organisation = project.organisation
        chunk = rows.select_related("entry", "account", "contact")[
            (page - 1) * PAGE_SIZE : page * PAGE_SIZE
        ]
        sign = 1 if kind == "cost" else -1
        lines = [
            {
                "date": line.date,
                "journal": format_journal_number(organisation, line.entry.number)
                if line.entry.number
                else "",
                "narration": line.entry.narration,
                "description": line.description,
                "account": {"code": line.account.code, "name": line.account.name},
                "contact": line.contact.display_name if line.contact is not None else "",
                "amount": _money((line.debit - line.credit) * sign),
                "source": source_link(organisation, line.entry),
            }
            for line in chunk
        ]
        return Response(
            {
                "kind": kind,
                "total": _money(total),
                "count": count,
                "page": page,
                "pages": pages,
                "page_size": PAGE_SIZE,
                "lines": lines,
            }
        )


class TaskListView(APIView):
    queryset = ProjectTask._base_manager.none()

    @requires_permission(PROJECTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="projects_tasks_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, project_public_id: Any) -> Response:
        project = _project(project_public_id)
        tasks = project.tasks.filter(deleted_at__isnull=True).order_by("position", "pk")
        return Response({"results": [task_body(t) for t in tasks]})

    @requires_permission(PROJECTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="projects_tasks_create",
        request=TaskSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, project_public_id: Any) -> Response:
        project = _project(project_public_id)
        data = _valid(TaskSerializer, request.data, partial=False)
        if "position" not in data:
            data["position"] = project.tasks.filter(deleted_at__isnull=True).count()
        task = ProjectTask(organisation=project.organisation, project=project, **data)
        return Response(task_body(_saved(task)), status=201)


class TaskDetailView(APIView):
    queryset = ProjectTask._base_manager.none()

    def _task(self, project_public_id: Any, public_id: Any) -> ProjectTask:
        project = _project(project_public_id)
        found: ProjectTask | None = project.tasks.filter(
            public_id=public_id, deleted_at__isnull=True
        ).first()
        if found is None:
            raise NotFound(_("There's no such task."))
        return found

    @requires_permission(PROJECTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="projects_tasks_update",
        request=TaskSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, project_public_id: Any, public_id: Any) -> Response:
        task = self._task(project_public_id, public_id)
        for field, value in _valid(TaskSerializer, request.data, partial=True).items():
            setattr(task, field, value)
        return Response(task_body(_saved(task)))

    @requires_permission(PROJECTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="projects_tasks_delete", responses={204: None})
    def delete(
        self, request: Request, org: Any, project_public_id: Any, public_id: Any
    ) -> Response:
        self._task(project_public_id, public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
