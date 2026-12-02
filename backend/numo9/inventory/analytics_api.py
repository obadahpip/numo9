"""Inventory analytics APIs (H-09), under ``/api/v1/o/<org>/inventory/analytics/``.

- ``freshness`` — ``GET`` ``{as_of, updated_at, rows, duration_ms}``: when the sales fact snapshot
  was last rebuilt in full (the "as of" stamp of every analytics figure) and last updated by a
  document (H-09-T05);
- ``refresh`` — ``POST``: rebuild the organisation's snapshot now (``status: done`` with the new
  stamp) or, for a big organisation, in the background (``status: queued`` with the ``job``; the
  job tray follows it) (H-09-T05).

Permission ``inventory.analytics.view``; feature ``inventory.items.read`` (the Inventory product).
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .analytics_models import SalesFactState
from .analytics_refresh import freshness, refresh
from .api import READ
from .permissions import ANALYTICS_VIEW

FEATURE = READ


class AnalyticsFreshnessView(APIView):
    queryset = SalesFactState._base_manager.none()  # tenant sweep: rows of SalesFactState

    @requires_permission(ANALYTICS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(
        operation_id="inventory_analytics_freshness",
        summary="When the inventory analytics were last rebuilt and updated",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(freshness(current_org()))


class AnalyticsRefreshView(APIView):
    queryset = SalesFactState._base_manager.none()

    @requires_permission(ANALYTICS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(
        operation_id="inventory_analytics_refresh",
        summary="Rebuild the inventory analytics now (or in the background for big organisations)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 202: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        body = refresh(current_org(), request.user)
        return Response(body, status=200 if body["status"] == "done" else 202)
