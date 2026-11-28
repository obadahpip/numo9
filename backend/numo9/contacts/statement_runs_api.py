"""Bulk statement runs API (D-07-T09), under ``/api/v1/o/<org>/``. Permissions
``contacts.contacts.view`` / ``.manage``; features ``accounting.contacts.read`` / ``.write`` (the
same as one contact's statement, B-02-T09).

- ``GET statement-runs`` — the runs, newest first, 50 a page;
- ``POST statement-runs`` ``{kind, as_at, from?, contacts?, include_zero?}`` — a **draft** run
  (``statement_runs.create_run``): ``contacts`` are customer ids, none = every customer with a
  balance whose statement preference is email; 201 with the preview;
- ``GET statement-runs/<id>`` — the run; a draft carries ``preview`` (each contact: amount due,
  aging, recipients, ``ready`` or ``skipped`` with the reason), a sent run its ``results``;
- ``POST statement-runs/<id>/send`` — send: now for up to 20 contacts (200, status ``done``), else
  in the background (202, status ``running`` with ``job`` — the job tray follows it, A-08).

Refusals: ``400 {code, detail}`` with the ``contacts.run.*`` code.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .api import READ, WRITE
from .models import StatementRun, StatementRunStatus, StatementSendKind
from .permissions import CONTACTS_MANAGE, CONTACTS_VIEW
from .statement_runs import StatementRunRefused, create_run, execute_run, preview_run

PAGE_SIZE = 50


def run_row(run: StatementRun) -> dict[str, Any]:
    return {
        "id": str(run.public_id),
        "kind": run.kind,
        "as_at": run.as_at.isoformat(),
        "period_start": run.period_start.isoformat() if run.period_start else None,
        "contacts": list(run.contacts or []),
        "include_zero": run.include_zero,
        "status": run.status,
        "status_label": str(StatementRunStatus(run.status).label),
        "sent_count": run.sent_count,
        "skipped_count": run.skipped_count,
        "failed_count": run.failed_count,
        "job": str(run.job_run.public_id) if run.job_run_id and run.job_run else None,
        "run_at": run.run_at.isoformat() if run.run_at else None,
        "created_at": run.created_at.isoformat(),
    }


def run_detail(run: StatementRun) -> dict[str, Any]:
    body = run_row(run)
    if run.status == StatementRunStatus.DRAFT:
        preview = preview_run(run)
        body["preview"] = preview
        body["ready_count"] = sum(1 for row in preview if row["status"] == "ready")
    else:
        body["results"] = list(run.results or [])
    return body


def _run(public_id: Any) -> StatementRun:
    found: StatementRun | None = (
        StatementRun.objects.select_related("organisation", "job_run")
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no statement run with this id in this organisation."))
    return found


def _refused(error: StatementRunRefused) -> Response:
    return Response(
        {"code": error.code or "invalid", "detail": " ".join(str(m) for m in error.messages)},
        status=status.HTTP_400_BAD_REQUEST,
    )


class RunSerializer(serializers.Serializer[Any]):
    kind = serializers.ChoiceField(choices=StatementSendKind.choices)
    as_at = serializers.DateField()
    start = serializers.DateField(required=False, allow_null=True)
    contacts = serializers.ListField(child=serializers.UUIDField(), required=False, default=list)
    include_zero = serializers.BooleanField(default=False)

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, dict) and "from" in data and "start" not in data:
            data = {**data, "start": data["from"]}
        return super().to_internal_value(data)


class StatementRunView(APIView):
    queryset = StatementRun._base_manager.none()


class StatementRunListView(StatementRunView):
    @requires_permission(CONTACTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="statement_runs_list",
        parameters=[OpenApiParameter("page", int)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = StatementRun.objects.filter(deleted_at__isnull=True).select_related("job_run")
        raw = str(request.query_params.get("page") or "1")
        page = int(raw) if raw.isdigit() and int(raw) > 0 else 1
        total = rows.count()
        chunk = rows.order_by("-created_at", "-pk")[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        return Response(
            {
                "count": total,
                "page": page,
                "pages": max(1, -(-total // PAGE_SIZE)),
                "results": [run_row(r) for r in chunk],
            }
        )

    @requires_permission(CONTACTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="statement_runs_create",
        request=RunSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = RunSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        try:
            run = create_run(
                current_org(),
                data["kind"],
                data["as_at"],
                request.user,
                start=data.get("start"),
                contacts=[str(c) for c in data["contacts"]],
                include_zero=data["include_zero"],
            )
        except StatementRunRefused as error:
            return _refused(error)
        return Response(run_detail(_run(run.public_id)), status=status.HTTP_201_CREATED)


class StatementRunDetailView(StatementRunView):
    @requires_permission(CONTACTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="statement_runs_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(run_detail(_run(public_id)))


class StatementRunSendView(StatementRunView):
    @requires_permission(CONTACTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="statement_runs_send",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 202: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        try:
            run = execute_run(_run(public_id), request.user)
        except StatementRunRefused as error:
            return _refused(error)
        done = _run(run.public_id)
        code = status.HTTP_202_ACCEPTED if done.status == StatementRunStatus.RUNNING else 200
        return Response(run_detail(done), status=code)
