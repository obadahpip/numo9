"""Bulk actions API of the invoices list (D-09-T05 for the D-09-T04 service), under
``/api/v1/o/<org>/``:

- ``POST invoices/bulk`` ``{action, invoices: [ids]}`` — start a job (``approve``, ``send``,
  ``statements``, ``export``, ``print``): 202 with the job; 400 ``sales.bulk.*`` for a bad
  selection, 403 when the role lacks the action's permission, 402 when the package lacks its
  feature;
- ``GET invoices/bulk/<id>`` — the job, its counts and **one row per invoice** (per customer for
  statements) with its outcome, reason and message: the bulk bar polls it until ``completed``;
- ``GET invoices/bulk/<id>/file`` — the export's CSV or the print's PDF (409 until completed);
- ``GET invoices/bulk/<id>/results`` — every row's outcome as CSV.

A job is its starter's: another person of the organisation gets 404, like an unknown id.
"""

from __future__ import annotations

from typing import Any

from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import require_feature, requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import bulk
from .invoices_api import APPROVE, READ, WRITE, invoice_url
from .models import SalesBulkAction, SalesBulkJob, SalesBulkStatus
from .permissions import INVOICES_VIEW

#: Action → the feature it needs (on top of the list's read feature).
FEATURES: dict[str, str] = {
    SalesBulkAction.APPROVE: APPROVE,
    SalesBulkAction.SEND: WRITE,
    SalesBulkAction.STATEMENTS: "accounting.contacts.write",
    SalesBulkAction.EXPORT: READ,
    SalesBulkAction.PRINT: READ,
}


class BulkCreateSerializer(serializers.Serializer[Any]):
    action = serializers.ChoiceField(choices=SalesBulkAction.choices)
    invoices = serializers.ListField(
        child=serializers.UUIDField(), max_length=bulk.MAX_ROWS, allow_empty=False
    )


def job_data(job: SalesBulkJob) -> dict[str, Any]:
    base = f"/api/v1/o/{job.organisation.public_id}/invoices/bulk/{job.public_id}"
    rows = job.rows.select_related("invoice", "contact", "organisation").order_by("position")
    has_file = job.action in (SalesBulkAction.EXPORT, SalesBulkAction.PRINT)
    return {
        "id": str(job.public_id),
        "action": job.action,
        "action_label": str(SalesBulkAction(job.action).label),
        "status": job.status,
        "total": job.total,
        "counts": job.counts(),
        "created_at": job.created_at.isoformat(),
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "file": f"{base}/file" if has_file and job.status == SalesBulkStatus.COMPLETED else None,
        "results": f"{base}/results",
        "rows": [
            {
                "position": row.position,
                "label": row.label,
                "invoice": None
                if row.invoice is None
                else {"id": str(row.invoice.public_id), "url": invoice_url(row.invoice)},
                "customer": None
                if row.contact is None
                else {"id": str(row.contact.public_id), "name": row.contact.display_name},
                "outcome": row.outcome,
                "reason": row.reason,
                "message": row.message,
            }
            for row in rows
        ],
    }


def _job(request: Request, job_id: Any) -> SalesBulkJob:
    found: SalesBulkJob | None = (
        SalesBulkJob.objects.select_related("organisation")
        .filter(public_id=job_id, created_by=request.user)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no bulk action with this id."))
    return found


class SalesBulkView(APIView):
    queryset = SalesBulkJob._base_manager.none()

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="invoices_bulk_create",
        request=BulkCreateSerializer,
        responses={202: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = BulkCreateSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        action = incoming.validated_data["action"]
        require_feature(FEATURES[action])
        try:
            job = bulk.create_job(
                current_org(), request.user, action, list(incoming.validated_data["invoices"])
            )
        except bulk.BulkRefused as refused:
            code = refused.code or "invalid"
            return Response(
                {"code": code, "detail": " ".join(str(m) for m in refused.messages)},
                status=status.HTTP_403_FORBIDDEN
                if code == "permission_denied"
                else status.HTTP_400_BAD_REQUEST,
            )
        return Response(job_data(job), status=status.HTTP_202_ACCEPTED)


class SalesBulkDetailView(APIView):
    queryset = SalesBulkJob._base_manager.none()

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="invoices_bulk_detail", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, job_id: Any) -> Response:
        return Response(job_data(_job(request, job_id)))


class SalesBulkFileView(APIView):
    queryset = SalesBulkJob._base_manager.none()

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="invoices_bulk_file", responses={200: OpenApiTypes.BINARY})
    def get(self, request: Request, org: Any, job_id: Any) -> Any:
        job = _job(request, job_id)
        if job.action not in (SalesBulkAction.EXPORT, SalesBulkAction.PRINT):
            raise NotFound(_("This bulk action has no file."))
        if job.status != SalesBulkStatus.COMPLETED:
            return Response(
                {"code": "sales.bulk.not_ready", "detail": _("The file isn't ready yet.")},
                status=status.HTTP_409_CONFLICT,
            )
        if job.action == SalesBulkAction.EXPORT:
            content, name = bulk.export_csv(job)
            kind = "text/csv; charset=utf-8"
        else:
            content, name = bulk.print_pdf(job)
            kind = "application/pdf"
        response = HttpResponse(content, content_type=kind)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


class SalesBulkResultsView(APIView):
    queryset = SalesBulkJob._base_manager.none()

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="invoices_bulk_results", responses={200: OpenApiTypes.BINARY})
    def get(self, request: Request, org: Any, job_id: Any) -> Any:
        job = _job(request, job_id)
        response = HttpResponse(bulk.results_csv(job), content_type="text/csv; charset=utf-8")
        stamp = job.created_at.strftime("%Y-%m-%d")
        response["Content-Disposition"] = f'attachment; filename="bulk-results-{stamp}.csv"'
        return response
