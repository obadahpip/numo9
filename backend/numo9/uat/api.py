"""UAT sign-off sheet API (T-02-T03), under ``/api/v1/platform/uat/``.

- ``GET runs`` (``uat.test``) — the runs with their progress;
- ``GET runs/<id>`` (``uat.test``) — a run: signature, deemed-acceptance date, progress per
  component and its rows (filters ``component``, ``status``, ``mine=1``, ``q``);
- ``PATCH runs/<id>`` (``uat.sign``) — delivery date, environment address;
- ``POST runs/<id>/sign`` (``uat.sign``) — sign off: typed name, ``signed`` or
  ``accepted_minor`` with the minor-defect list;
- ``PATCH rows/<id>`` (``uat.test``) — a row's result: status, blocked reason, defect link, notes;
- ``POST rows/<id>/evidence`` (``uat.test``) — multipart ``file``, or JSON ``text`` / ``url``;
- ``DELETE evidence/<id>`` (``uat.test``) — remove evidence;
- ``GET evidence/<id>/file`` (``uat.test``) — 302 to a 5-minute signed address of the file;
- ``GET runs/<id>/export/<xlsx|pdf>`` (``uat.test``) — the sheet with the screen's filters, the
  evidence index and the sign-off block (T-02-T05).

Platform console only: anyone without a platform permission gets 404, a platform user without
two-factor authentication 403 (``numo9.platform.api.platform_user``); a tester calling ``sign``
gets 403 ``permission.denied``.
"""

from __future__ import annotations

from typing import Any

from django.db.models import Q, QuerySet
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.files.storage import signed_key_url
from numo9.platform.api import platform_user
from numo9.rbac.drf import requires_permission

from . import services
from .evidence import summary as automated_summary
from .models import BlockedReason, RowStatus, RunStatus, UATEvidence, UATRow, UATRun
from .permissions import UAT_SIGN, UAT_TEST


class UserRefSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()


class EvidenceSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    kind = serializers.CharField()
    filename = serializers.CharField()
    content_type = serializers.CharField()
    size = serializers.IntegerField()
    text = serializers.CharField()
    url = serializers.CharField()
    created_at = serializers.DateTimeField()
    created_by = UserRefSerializer(allow_null=True)


class TestResultSerializer(serializers.Serializer[Any]):
    runner = serializers.CharField(help_text="pytest or playwright")
    test = serializers.CharField()
    file = serializers.CharField()
    outcome = serializers.CharField()
    matched_by = serializers.CharField(help_text="file (named in the script) or tag (the ref)")
    run_url = serializers.CharField()
    commit = serializers.CharField()
    recorded_at = serializers.DateTimeField()


class AutomatedSummarySerializer(serializers.Serializer[Any]):
    passed = serializers.IntegerField()
    failed = serializers.IntegerField()
    skipped = serializers.IntegerField()
    error = serializers.IntegerField()
    green = serializers.BooleanField(help_text="Linked tests, none failed (T-02-T28).")
    run_url = serializers.CharField()
    commit = serializers.CharField()
    recorded_at = serializers.DateTimeField(allow_null=True)


class RowSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    ref = serializers.CharField()
    component = serializers.CharField()
    deliverable = serializers.CharField()
    kind = serializers.CharField()
    criterion_source = serializers.CharField(help_text="plan or script")
    criterion = serializers.CharField()
    script_ref = serializers.CharField()
    steps = serializers.CharField()
    test_data = serializers.CharField()
    expected = serializers.CharField()
    gap_refs = serializers.CharField()
    deep_link = serializers.CharField(help_text="Full address in the run's environment.")
    status = serializers.ChoiceField(choices=RowStatus.choices)
    blocked_reason = serializers.CharField()
    tester = UserRefSerializer(allow_null=True)
    tested_at = serializers.DateTimeField(allow_null=True)
    defect_url = serializers.CharField()
    notes = serializers.CharField()
    evidence = EvidenceSerializer(many=True)
    automated = TestResultSerializer(many=True, help_text="Latest CI results linked to the row.")
    automated_summary = AutomatedSummarySerializer()


class ProgressSerializer(serializers.Serializer[Any]):
    total = serializers.IntegerField()
    not_started = serializers.IntegerField()
    passed = serializers.IntegerField()
    failed = serializers.IntegerField()
    blocked = serializers.IntegerField()


class ComponentProgressSerializer(ProgressSerializer):
    component = serializers.CharField()


class RunSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()
    phase = serializers.IntegerField()
    environment = serializers.CharField()
    environment_url = serializers.CharField()
    status = serializers.ChoiceField(choices=RunStatus.choices)
    delivered_at = serializers.DateField(allow_null=True)
    deemed_acceptance_on = serializers.DateField(allow_null=True)
    signed_by = UserRefSerializer(allow_null=True)
    signed_name = serializers.CharField()
    signed_at = serializers.DateTimeField(allow_null=True)
    minor_defects = serializers.CharField()
    progress = ProgressSerializer()


class RunListSerializer(serializers.Serializer[Any]):
    runs = RunSerializer(many=True)


class RunDetailSerializer(RunSerializer):
    components = ComponentProgressSerializer(many=True)
    rows = RowSerializer(many=True)
    can_sign = serializers.BooleanField()


class RunUpdateSerializer(serializers.Serializer[Any]):
    delivered_at = serializers.DateField(required=False, allow_null=True)
    environment_url = serializers.URLField(required=False, allow_blank=True)


class SignSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=120, allow_blank=True)
    decision = serializers.ChoiceField(
        choices=[RunStatus.SIGNED.value, RunStatus.ACCEPTED_MINOR.value]
    )
    minor_defects = serializers.CharField(required=False, allow_blank=True, default="")


class RowUpdateSerializer(serializers.Serializer[Any]):
    status = serializers.ChoiceField(choices=RowStatus.choices, required=False)
    blocked_reason = serializers.ChoiceField(
        choices=[("", ""), *BlockedReason.choices], required=False
    )
    defect_url = serializers.URLField(required=False, allow_blank=True, max_length=500)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=4000)


class EvidenceCreateSerializer(serializers.Serializer[Any]):
    file = serializers.FileField(required=False)
    text = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    url = serializers.URLField(required=False, allow_blank=True, max_length=500)


def _user(user: Any) -> dict[str, Any] | None:
    return {"id": user.public_id, "name": user.name or user.email} if user else None


def evidence_data(item: UATEvidence) -> dict[str, Any]:
    return {
        "id": item.public_id,
        "kind": item.kind,
        "filename": item.filename,
        "content_type": item.content_type,
        "size": item.size,
        "text": item.text,
        "url": item.url,
        "created_at": item.created_at,
        "created_by": _user(item.created_by),
    }


def row_data(row: UATRow, run: UATRun) -> dict[str, Any]:
    link = row.deep_link
    if link and run.environment_url:
        link = run.environment_url.rstrip("/") + link
    return {
        "id": row.public_id,
        "ref": row.ref,
        "component": row.component,
        "deliverable": row.deliverable,
        "kind": row.kind,
        "criterion_source": row.source,
        "criterion": row.criterion,
        "script_ref": row.script_ref,
        "steps": row.steps,
        "test_data": row.test_data,
        "expected": row.expected,
        "gap_refs": row.gap_refs,
        "deep_link": link,
        "status": row.status,
        "blocked_reason": row.blocked_reason,
        "tester": _user(row.tester),
        "tested_at": row.tested_at,
        "defect_url": row.defect_url,
        "notes": row.notes,
        "evidence": [evidence_data(item) for item in row.evidence.all()],
        "automated": [
            {
                "runner": item.source,
                "test": item.test_id,
                "file": item.file,
                "outcome": item.outcome,
                "matched_by": item.matched_by,
                "run_url": item.run_url,
                "commit": item.commit,
                "recorded_at": item.recorded_at,
            }
            for item in row.test_results.all()
        ],
        "automated_summary": automated_summary(row.test_results.all()),
    }


def run_data(run: UATRun) -> dict[str, Any]:
    return {
        "id": run.public_id,
        "name": run.name,
        "phase": run.phase,
        "environment": run.environment,
        "environment_url": run.environment_url,
        "status": run.status,
        "delivered_at": run.delivered_at,
        "deemed_acceptance_on": services.deemed_acceptance_on(run),
        "signed_by": _user(run.signed_by),
        "signed_name": run.signed_name,
        "signed_at": run.signed_at,
        "minor_defects": run.minor_defects,
        "progress": services.progress(run.rows.all()),
    }


def filtered_rows(run: UATRun, params: Any, user: Any) -> QuerySet[UATRow]:
    rows = run.rows.select_related("tester").prefetch_related(
        "evidence__created_by", "test_results"
    )
    components = [c for c in params.getlist("component") if c]
    if components:
        rows = rows.filter(component__in=components)
    statuses = [s for s in params.getlist("status") if s in RowStatus.values]
    if statuses:
        rows = rows.filter(status__in=statuses)
    if params.get("mine") in ("1", "true"):
        rows = rows.filter(tester=user)
    query = (params.get("q") or "").strip()[:100]
    if query:
        rows = rows.filter(
            Q(ref__icontains=query) | Q(criterion__icontains=query) | Q(steps__icontains=query)
        )
    return rows.order_by("position", "ref")


def _run(run_id: Any) -> UATRun:
    return get_object_or_404(UATRun.objects.select_related("signed_by"), public_id=run_id)


class RunListView(APIView):
    required_feature = CORE

    @requires_permission(UAT_TEST.key)
    @extend_schema(
        operation_id="platform_uat_runs_list",
        summary="UAT runs with their progress",
        responses=RunListSerializer,
    )
    def get(self, request: Request) -> Response:
        platform_user(request)
        runs = UATRun.objects.select_related("signed_by").order_by("-created_at")
        return Response({"runs": [run_data(run) for run in runs]})


class RunDetailView(APIView):
    required_feature = CORE

    @requires_permission(UAT_TEST.key)
    @extend_schema(
        operation_id="platform_uat_run",
        summary="A UAT run: signature, progress per component and its rows",
        parameters=[
            OpenApiParameter("component", OpenApiTypes.STR, many=True),
            OpenApiParameter("status", OpenApiTypes.STR, many=True, enum=RowStatus.values),
            OpenApiParameter("mine", OpenApiTypes.BOOL, description="Rows I tested"),
            OpenApiParameter("q", OpenApiTypes.STR, description="Ref, criterion or steps contain"),
        ],
        responses=RunDetailSerializer,
    )
    def get(self, request: Request, run_id: Any) -> Response:
        user, permissions = platform_user(request)
        run = _run(run_id)
        rows = filtered_rows(run, request.query_params, user)
        return Response(
            {
                **run_data(run),
                "components": services.by_component(run),
                "rows": [row_data(row, run) for row in rows],
                "can_sign": UAT_SIGN.key in permissions and not services.is_locked(run),
            }
        )

    @requires_permission(UAT_SIGN.key)
    @extend_schema(
        operation_id="platform_uat_run_update",
        summary="Set the run's delivery date (Agreement 7.4) and environment address",
        request=RunUpdateSerializer,
        responses=RunSerializer,
    )
    def patch(self, request: Request, run_id: Any) -> Response:
        user, _permissions = platform_user(request)
        body = RunUpdateSerializer(data=request.data, partial=True)
        body.is_valid(raise_exception=True)
        run = services.update_run(_run(run_id), user, **body.validated_data)
        return Response(run_data(run))


class RunSignView(APIView):
    required_feature = CORE

    @requires_permission(UAT_SIGN.key)
    @extend_schema(
        operation_id="platform_uat_run_sign",
        summary="Sign the run off as the client's decision-maker",
        request=SignSerializer,
        responses=RunSerializer,
    )
    def post(self, request: Request, run_id: Any) -> Response:
        user, _permissions = platform_user(request)
        body = SignSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        run = services.sign(_run(run_id), user, **body.validated_data)
        return Response(run_data(run))


def _row(row_id: Any) -> UATRow:
    return get_object_or_404(UATRow.objects.select_related("run"), public_id=row_id)


class RowDetailView(APIView):
    required_feature = CORE

    @requires_permission(UAT_TEST.key)
    @extend_schema(
        operation_id="platform_uat_row_update",
        summary="Record a row's result: status, blocked reason, defect link, notes",
        request=RowUpdateSerializer,
        responses=RowSerializer,
    )
    def patch(self, request: Request, row_id: Any) -> Response:
        user, _permissions = platform_user(request)
        body = RowUpdateSerializer(data=request.data, partial=True)
        body.is_valid(raise_exception=True)
        row = services.record_result(_row(row_id), user, **body.validated_data)
        return Response(row_data(_row(row.public_id), row.run))


class RowEvidenceView(APIView):
    required_feature = CORE

    @requires_permission(UAT_TEST.key)
    @extend_schema(
        operation_id="platform_uat_evidence_add",
        summary="Add evidence to a row: a file (multipart), pasted text or a link",
        request={
            "multipart/form-data": EvidenceCreateSerializer,
            "application/json": EvidenceCreateSerializer,
        },
        responses={201: EvidenceSerializer},
    )
    def post(self, request: Request, row_id: Any) -> Response:
        user, _permissions = platform_user(request)
        body = EvidenceCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        upload = body.validated_data.get("file")
        evidence = services.add_evidence(
            _row(row_id),
            user,
            data=upload.read() if upload is not None else None,
            filename=upload.name if upload is not None else "",
            text=body.validated_data.get("text", ""),
            url=body.validated_data.get("url", ""),
        )
        return Response(evidence_data(evidence), status=201)


def _evidence(evidence_id: Any) -> UATEvidence:
    return get_object_or_404(
        UATEvidence.objects.select_related("row__run", "created_by"), public_id=evidence_id
    )


class EvidenceDetailView(APIView):
    required_feature = CORE

    @requires_permission(UAT_TEST.key)
    @extend_schema(
        operation_id="platform_uat_evidence_delete",
        summary="Remove evidence",
        responses={204: None},
    )
    def delete(self, request: Request, evidence_id: Any) -> Response:
        user, _permissions = platform_user(request)
        services.remove_evidence(_evidence(evidence_id), user)
        return Response(status=204)


class EvidenceFileView(APIView):
    required_feature = CORE

    @requires_permission(UAT_TEST.key)
    @extend_schema(
        operation_id="platform_uat_evidence_file",
        summary="Open an evidence file (302 to a 5-minute signed address)",
        responses={302: None},
    )
    def get(self, request: Request, evidence_id: Any) -> HttpResponseRedirect:
        platform_user(request)
        item = _evidence(evidence_id)
        if item.kind != "file":
            from rest_framework.exceptions import NotFound

            raise NotFound
        signed = signed_key_url(item.file_key, name=item.filename, mime=item.content_type)
        return HttpResponseRedirect(signed.url)


class RunExportView(APIView):
    required_feature = CORE

    @requires_permission(UAT_TEST.key)
    @extend_schema(
        operation_id="platform_uat_run_export",
        summary="Export the sheet (screen's filters) with its evidence index: XLSX or PDF",
        parameters=[
            OpenApiParameter("component", OpenApiTypes.STR, many=True),
            OpenApiParameter("status", OpenApiTypes.STR, many=True, enum=RowStatus.values),
            OpenApiParameter("mine", OpenApiTypes.BOOL),
            OpenApiParameter("q", OpenApiTypes.STR),
        ],
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, run_id: Any, kind: str) -> HttpResponse:
        from . import export
        from .audit import log

        user, _permissions = platform_user(request)
        if kind not in export.FORMATS:
            from rest_framework.exceptions import NotFound

            raise NotFound
        run = _run(run_id)
        rows = list(filtered_rows(run, request.query_params, user))
        locale = user.locale or "en-CA"
        writer = export.write_xlsx if kind == "xlsx" else export.write_pdf
        content = writer(run, rows, locale)
        log(
            "uat.run.exported",
            run,
            user=user,
            meta={"format": kind, "rows": len(rows), "filters": dict(request.query_params.lists())},
        )
        response = HttpResponse(content, content_type=export.CONTENT_TYPES[kind])
        stamp = run.name.lower().replace(" ", "-")
        response["Content-Disposition"] = f'attachment; filename="uat-{stamp}.{kind}"'
        return response
