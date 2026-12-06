"""Pay stub and payroll register endpoints (N-05-T08), under ``/api/v1/o/<org>/payroll/``.

- ``GET runs/<id>/stubs`` — the run's stubs: generation status (the latest batch: kind, status,
  total / ready / failed, job), one row per employee with the **current** version (number of
  versions, net, language, status, error), and the register tie-out (N-05-T07). ``POST`` — start
  the generation now (``retry: true`` retries the failed stubs of the latest batch); stubs exist
  only for posted runs (409 ``payroll.stubs.not_posted``);
- ``GET stubs/<id>`` — one stub version: the issued figures (``data``, ``StubData`` JSON), the
  run, its versions (who, when, why), the line and journal for the drill-down; ``GET
  stubs/<id>/pdf`` — a 5-minute signed URL of its PDF (``?download=1`` as an attachment; 409
  while it isn't ready);
- ``POST stubs/<id>/reissue`` ``{"reason", "source_run"?}`` — re-issue after a correction
  (N-05-T10): 202 with the new pending version (made by the generation job, current once
  ready; the old version kept); 409 ``payroll.stubs.reason_required`` / ``not_current`` /
  ``reissue_pending``;
- ``POST runs/<id>/tieout`` — check the register against the payroll journal again (the stored
  result; a failure alerts like the check after posting);
- ``GET reports/register`` — the payroll register (K-01 ``payroll_register``: ``run`` or
  ``date_from`` / ``date_to``, ``department``, ``group_by``) with the tie-out of each run in it;
  ``?file=pdf|xlsx|csv`` exports it.

Permissions: reading needs ``payroll.runs.view``, starting a generation, a retry and a tie-out
check ``payroll.runs.post`` (re-issue, N-05-T10, too); feature keys ``payroll.core.read`` /
``payroll.core.write`` (402 without Payroll). Another organisation's run or stub is a 404.
**Employee scope**: employees read their own stubs through self-service (M-06,
``/api/v1/me/pay-stubs``, which reads ``numo9.payroll.stubs.current_stubs`` and
``stub_file_url``); these payroll endpoints are never open to the Employee role.
"""

from __future__ import annotations

from typing import Any

from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.orgsettings.locks import acting_user
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org

from . import stubs as service
from .models import PayrollTieOut, PayRun, PayStub, PayStubBatch
from .permissions import RUNS_POST, RUNS_VIEW
from .runs import PayRunRefused
from .runs_api import READ, WRITE, _run, refused


def _money(value: Any) -> str:
    return f"{value:.2f}"


def _name(user: Any) -> str | None:
    if user is None:
        return None
    return str(getattr(user, "name", "") or getattr(user, "email", ""))


def _stub(public_id: Any) -> PayStub:
    found: PayStub | None = (
        PayStub.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("run", "worker", "line", "replaces", "created_by", "run__journal")
        .first()
    )
    if found is None:
        raise NotFound(_("There's no pay stub with this id in this organisation."))
    return found


def batch_json(batch: PayStubBatch | None) -> dict[str, Any] | None:
    if batch is None:
        return None
    return {
        "id": str(batch.public_id),
        "kind": batch.kind,
        "status": batch.status,
        "status_label": str(batch.get_status_display()),
        "total": batch.total,
        "ready": batch.ready,
        "failed": batch.failed,
        "chunks": batch.chunks,
        "job": str(batch.job.public_id) if batch.job is not None else None,
        "created_by": _name(batch.created_by),
        "created_at": batch.created_at.isoformat(),
        "finished_at": batch.finished_at.isoformat() if batch.finished_at else None,
    }


def tieout_json(run: PayRun) -> dict[str, Any] | None:
    found = PayrollTieOut.objects.filter(run=run).first()
    if found is None:
        return None
    return {
        "status": found.status,
        "status_label": str(found.get_status_display()),
        "checked_at": found.checked_at.isoformat(),
        "checked_by": _name(found.checked_by),
        "difference": _money(found.difference),
        "rows": found.rows,
    }


def stub_row(stub: PayStub, versions: int = 1) -> dict[str, Any]:
    worker = stub.worker
    return {
        "id": str(stub.public_id),
        "worker": {
            "id": str(worker.public_id),
            "name": str(worker.display_name),
            "employee_number": worker.employee_number or "",
        },
        "line": stub.line_id,
        "version": stub.version,
        "versions": versions,
        "is_current": stub.is_current,
        "status": stub.status,
        "status_label": str(stub.get_status_display()),
        "error": stub.error,
        "language": stub.language,
        "net": _money(stub.net),
        "file_name": stub.file_name,
        "generated_at": stub.generated_at.isoformat() if stub.generated_at else None,
        "reason": stub.reason,
        "emailed_at": stub.emailed_at.isoformat() if stub.emailed_at else None,  # N-05-T05
    }


def run_stubs(run: PayRun, user: Any) -> dict[str, Any]:
    from django.db.models import Count

    counts = dict(
        PayStub.objects.filter(run=run)
        .values("line_id")
        .annotate(n=Count("id"))
        .values_list("line_id", "n")
    )
    current = (
        PayStub.objects.filter(run=run, is_current=True)
        .select_related("worker")
        .order_by("worker__legal_last_name", "worker__legal_first_name", "id")
    )
    batch = (
        PayStubBatch.objects.filter(run=run)
        .select_related("job", "created_by")
        .order_by("-created_at", "-id")
        .first()
    )
    return {
        "run": {
            "id": str(run.public_id),
            "number": run.number,
            "status": run.status,
            "pay_date": run.pay_date.isoformat(),
            "posted": run.journal_id is not None,
            "journal": (
                {"id": str(run.journal.public_id), "number": run.journal.number}
                if run.journal is not None
                else None
            ),
        },
        "batch": batch_json(batch),
        "stubs": [stub_row(stub, counts.get(stub.line_id, 1)) for stub in current],
        "tieout": tieout_json(run),
        "can": {"generate": bool(user and has_perm(user, run.organisation, RUNS_POST.key))},
    }


class RunStubsView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_run_stubs",
        summary="A pay run's stubs: generation status, current versions, tie-out",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(run_stubs(_run(public_id), acting_user()))

    @requires_permission(RUNS_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_run_stubs_generate",
        summary="Make the run's pay stubs now (or retry the failed ones)",
        request=OpenApiTypes.OBJECT,
        responses={202: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        user = acting_user()
        run = _run(public_id)
        try:
            data = request.data if isinstance(request.data, dict) else {}
            if data.get("retry"):
                latest = PayStubBatch.objects.filter(run=run).order_by("-created_at", "-id").first()
                if latest is None or not latest.failed:
                    raise service.StubsRefused(
                        _("There are no failed stubs to make again."),
                        code="payroll.stubs.nothing_to_retry",
                    )
                service.retry_failed(latest, user)
            else:
                service.start_generation(run, user)
        except PayRunRefused as error:
            return refused(error)
        return Response(run_stubs(run, user), status=status.HTTP_202_ACCEPTED)


class StubDetailView(APIView):
    queryset = PayStub._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_stub",
        summary="One pay stub version: issued figures, versions, line and journal",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        stub = _stub(public_id)
        versions = (
            PayStub.objects.filter(line_id=stub.line_id)
            .select_related("created_by")
            .order_by("-version")
        )
        run = stub.run
        return Response(
            {
                **stub_row(stub, versions.count()),
                "data": stub.data,
                "run": {
                    "id": str(run.public_id),
                    "number": run.number,
                    "pay_date": run.pay_date.isoformat(),
                    "journal": (
                        {"id": str(run.journal.public_id), "number": run.journal.number}
                        if run.journal is not None
                        else None
                    ),
                },
                "history": [
                    {
                        "id": str(version.public_id),
                        "version": version.version,
                        "is_current": version.is_current,
                        "status": version.status,
                        "created_at": version.created_at.isoformat(),
                        "created_by": _name(version.created_by),
                        "reason": version.reason,
                        "net": _money(version.net),
                    }
                    for version in versions
                ],
                "can": {"reissue": has_perm(acting_user(), run.organisation, RUNS_POST.key)},
            }
        )


class StubPdfView(APIView):
    queryset = PayStub._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_stub_pdf",
        summary="A 5-minute signed URL of a pay stub's PDF",
        parameters=[OpenApiParameter("download", bool)],
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        stub = _stub(public_id)
        if stub.status != "ready" or not stub.file_key:
            return Response(
                {
                    "code": "payroll.stubs.not_ready",
                    "detail": _("This pay stub isn't ready yet."),
                },
                status=status.HTTP_409_CONFLICT,
            )
        signed = service.stub_file_url(
            stub, download=request.query_params.get("download") in ("1", "true")
        )
        return Response(
            {"url": signed.url, "expires_at": signed.expires_at.isoformat(), "name": stub.file_name}
        )


class StubReissueView(APIView):
    queryset = PayStub._base_manager.none()

    @requires_permission(RUNS_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_stub_reissue",
        summary="Re-issue a pay stub after a correction: a new version, the old one kept",
        request=OpenApiTypes.OBJECT,
        responses={202: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        data = request.data if isinstance(request.data, dict) else {}
        stub = _stub(public_id)
        source = None
        if data.get("source_run"):
            source = _run(data["source_run"])
        try:
            created = service.reissue(
                stub, acting_user(), str(data.get("reason") or ""), source_run=source
            )
        except PayRunRefused as error:
            return refused(error)
        return Response(
            {**stub_row(created, created.version), "replaces": str(stub.public_id)},
            status=status.HTTP_202_ACCEPTED,
        )


class RunTieOutView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_run_tieout",
        summary="Check the payroll register against the run's payroll journal, per GL account",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .tieout import run_check

        run = _run(public_id)
        if run.journal_id is None:
            return Response(
                {
                    "code": "payroll.tieout.not_posted",
                    "detail": _("%(run)s isn't posted: there is no payroll journal to tie out to.")
                    % {"run": str(run)},
                },
                status=status.HTTP_409_CONFLICT,
            )
        run_check(run, acting_user())
        return Response(tieout_json(run))


REGISTER_PARAMS = ("run", "date_from", "date_to", "department", "group_by")


class RegisterView(APIView):
    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_register",
        summary="The payroll register (rows employees, columns items, totals, by department)",
        parameters=[
            *(OpenApiParameter(name, str) for name in REGISTER_PARAMS),
            OpenApiParameter("file", str, enum=["pdf", "xlsx", "csv"]),
        ],
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response | HttpResponse:
        from numo9.reports.engine import ReportError, registry
        from numo9.reports.exports import FORMATS, export_report
        from numo9.reports.runner import report_body

        from .register import selection

        query = request.query_params
        raw = {name: query[name] for name in REGISTER_PARAMS if query.get(name)}
        organisation = current_org()
        report = registry.get("payroll_register")
        try:
            body = report_body(organisation, report, raw, today=timezone.localdate())
            run_ids = list(
                selection(organisation, report.clean_params(raw))
                .values_list("run_id", flat=True)
                .distinct()
            )
        except ReportError as error:
            return Response(
                {"code": error.code, "detail": str(error)}, status=status.HTTP_400_BAD_REQUEST
            )
        fmt = query.get("file")
        if fmt:
            if fmt not in FORMATS:
                return Response(
                    {"code": "reports.export.format", "detail": f"file must be {FORMATS}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            name, content_type, data = export_report(body, fmt)
            response = HttpResponse(data, content_type=content_type)
            response["Content-Disposition"] = f'attachment; filename="{name}"'
            return response
        runs = PayRun.objects.filter(pk__in=run_ids).select_related("journal")
        body["runs"] = [
            {
                "id": str(run.public_id),
                "number": run.number,
                "pay_date": run.pay_date.isoformat(),
                "status": run.status,
                "journal": (
                    {"id": str(run.journal.public_id), "number": run.journal.number}
                    if run.journal is not None
                    else None
                ),
                "tieout": tieout_json(run),
            }
            for run in runs.order_by("pay_date", "year", "sequence")
        ]
        return Response(body)


__all__ = [
    "RegisterView",
    "RunStubsView",
    "RunTieOutView",
    "StubReissueView",
    "StubDetailView",
    "StubPdfView",
    "run_stubs",
]
