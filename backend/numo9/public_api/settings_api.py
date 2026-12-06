"""Settings › Developers API of the web app (W-01-T27 request log; T28 keys, OAuth apps,
webhooks), under ``/api/v1/o/<org>/developers/``.

Permission ``organisation.settings.manage`` (owners and admins), feature ``CORE``: every
organisation can integrate; what a credential may then do is limited by its scopes and the
package (402 at call time). Another organisation's rows are a 404 (organisation-scoped managers
and row-level security).

- ``request-log`` — GET the last calls (newest first): ``?credential=<id>`` one key or app,
  ``?status=2xx|4xx|5xx``, ``?before=<ISO time>`` the next page, ``?limit=`` 1–200 (default 50).
"""

from __future__ import annotations

from typing import Any

from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import requires_permission

from .models import ApiRequestLog

MANAGE = "organisation.settings.manage"
STATUS_CLASSES = {"2xx": (200, 299), "3xx": (300, 399), "4xx": (400, 499), "5xx": (500, 599)}


class RequestLogSerializer(serializers.ModelSerializer[ApiRequestLog]):
    id = serializers.UUIDField(source="public_id", read_only=True)

    class Meta:
        model = ApiRequestLog
        fields = (
            "id", "created_at", "credential_kind", "credential_id", "credential_name", "method",
            "path", "status_code", "latency_ms", "request_id",
        )  # fmt: skip
        read_only_fields = fields


def _limit(request: Request) -> int:
    try:
        return max(1, min(200, int(request.query_params.get("limit", 50))))
    except ValueError:
        raise ValidationError({"limit": [_("Enter a number from 1 to 200.")]}) from None


class RequestLogView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="developers_request_log",
        summary="Public API calls of the organisation's credentials (30 days, no bodies)",
        parameters=[
            OpenApiParameter("credential", str),
            OpenApiParameter("status", str, enum=list(STATUS_CLASSES)),
            OpenApiParameter("before", str),
            OpenApiParameter("limit", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = ApiRequestLog.objects.all()
        params = request.query_params
        if params.get("credential"):
            rows = rows.filter(credential_id=params["credential"])
        band = params.get("status")
        if band:
            if band not in STATUS_CLASSES:
                raise ValidationError({"status": [_("Use 2xx, 3xx, 4xx or 5xx.")]})
            low, high = STATUS_CLASSES[band]
            rows = rows.filter(status_code__gte=low, status_code__lte=high)
        if params.get("before"):
            moment = parse_datetime(params["before"])
            if moment is None:
                raise ValidationError({"before": [_("Enter a date and time (ISO 8601).")]})
            rows = rows.filter(created_at__lt=moment)
        limit = _limit(request)
        page = list(rows.order_by("-created_at", "-pk")[: limit + 1])
        more = len(page) > limit
        page = page[:limit]
        return Response(
            {
                "results": RequestLogSerializer(page, many=True).data,
                "has_more": more,
                "next_before": page[-1].created_at.isoformat() if more and page else None,
            }
        )
