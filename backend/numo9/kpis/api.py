"""Management KPI APIs (H-13), under ``/api/v1/o/<org>/analytics/kpis``.

- ``cost-accounts`` (H-13-T07) — ``GET`` the cost-account mapping (fixed / variable rows, the
  choices: active expense accounts and the expense sub-types, the last change); ``PUT {"fixed":
  [{"account": id} | {"subtype": code}], "variable": […]}`` replaces it
  (``costs.save_cost_mapping``) — refusals 400 ``{"code": "kpis.cost_accounts.invalid",
  "errors": {"fixed.0": "…"}}``, nothing saved; audited.

The cost-account mapping is an organisation setting shared by every KPI group, so it is declared
``CORE`` (every organisation); each group's figures are gated by the group's own feature key.
Permissions ``reports.kpis.view`` (read) / ``reports.kpis.manage`` (change).
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE, requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .costs import CostMappingInvalid, cost_mapping, save_cost_mapping
from .models import KpiCostAccount
from .permissions import KPIS_MANAGE, KPIS_VIEW


class CostAccountsView(APIView):
    queryset = KpiCostAccount._base_manager.none()

    @requires_permission(KPIS_VIEW.key)
    @requires_feature(CORE)  # an organisation setting shared by every KPI group
    @extend_schema(
        operation_id="kpis_cost_accounts",
        summary="The accounts mapped as fixed and variable costs for the KPIs, and the choices",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(cost_mapping(current_org()))

    @requires_permission(KPIS_MANAGE.key)
    @requires_feature(CORE)
    @extend_schema(
        operation_id="kpis_cost_accounts_update",
        summary="Replace the fixed and variable cost accounts (accounts or account groups)",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        try:
            return Response(save_cost_mapping(current_org(), request.data, request.user))
        except CostMappingInvalid as error:
            return Response(
                {"code": "kpis.cost_accounts.invalid", "errors": error.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
