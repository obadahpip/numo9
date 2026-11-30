"""Bulk edit API of the items list (H-01-T22), under ``/api/v1/o/<org>/inventory/``.

- ``POST items/bulk`` ``{action, items: [ids], values: {...}}`` — start the job (``category``,
  ``tax_codes``, ``accounts``, ``archive``, ``reactivate``): 202 with the job; 400 for a bad
  selection or values.
- ``GET items/bulk/<id>`` — the job: status, progress and, once done, its counts and one row per
  item (succeeded / skipped / failed, with the changes or the reason). A job is its starter's.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.jobs.models import JobRun
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .api import WRITE
from .bulk_edit import MAX_ITEMS, start_bulk_edit
from .models import Item
from .permissions import ITEMS_MANAGE

TASK = "numo9.items.bulk_edit"


class BulkEditSerializer(serializers.Serializer[Any]):
    action = serializers.CharField()
    items = serializers.ListField(child=serializers.CharField(), max_length=MAX_ITEMS)
    values = serializers.DictField(required=False, default=dict)


def job_data(run: JobRun) -> dict[str, Any]:
    result = run.result if isinstance(run.result, dict) else {}
    return {
        "id": str(run.public_id),
        "status": run.status,
        "done": run.status in ("succeeded", "failed", "dead"),
        "progress": {"done": run.progress_done, "total": run.progress_total},
        "action": (run.payload or {}).get("action", ""),
        "counts": result.get("counts"),
        "rows": result.get("rows", []),
        "error": run.error_message,
    }


class ItemBulkView(APIView):
    queryset = Item._base_manager.none()

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_items_bulk_edit",
        summary="Bulk edit items (category, tax codes, accounts, archive) as a job",
        request=BulkEditSerializer,
        responses={202: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = BulkEditSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        try:
            run = start_bulk_edit(
                current_org(), request.user, data["action"], data["items"], data["values"]
            )
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(job_data(run), status=202)


class ItemBulkDetailView(APIView):
    queryset = Item._base_manager.none()

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_items_bulk_edit_detail", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any, job_id: Any) -> Response:
        run = JobRun.objects.filter(
            public_id=job_id, task_name=TASK, created_by=request.user
        ).first()
        if run is None:
            raise NotFound(_("There's no bulk edit with this id."))
        return Response(job_data(run))
