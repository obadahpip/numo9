"""Management KPI APIs (H-13), under ``/api/v1/o/<org>/analytics/kpis``.

- ``(root)`` (H-13-T08) — ``GET ?group=inventory&preset=…|from=…&to=…&compare=previous|prior_year|
  none&trend=0…12`` (defaults: inventory, this quarter, previous period, 6): the KPI grid
  (``presenter.grid_body``) — every KPI with value, compare, change, threshold status, n/a reason
  and action, formula and inputs (the explainer) and the trend;
- ``export`` — the same parameters + ``type=xlsx|pdf``: the grid as a workbook or a Letter PDF;
- ``<key>/detail`` — one KPI with a 12-period trend and its inputs in the compare period too;
  ``<key>/export`` — that detail as XLSX;
- ``<key>/threshold`` — ``PUT {"target", "alert"}`` / ``DELETE``: the organisation's threshold
  (``thresholds.set_threshold``; refusals 400 ``{"code": "kpis.threshold.invalid", "field",
  "detail"}``); audited.

The figures are gated by the **group's feature key** at run time (``require_feature``: 402
``entitlement.feature_not_in_package`` naming the product — Inventory for ``inventory``), and the
group's extra permission when it declares one; the views declare ``CORE`` for that reason, like the
report runner (K-01). An unknown KPI key is a refused parameter (400, field ``key``: the key names a
platform definition, not an organisation row); bad parameters → 400 ``{"code": "kpis.parameter",
"field", "detail"}``.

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

from decimal import Decimal
from typing import Any

from django.http import HttpResponse
from django.utils import translation
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE, require_feature, requires_feature
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org

from .costs import CostMappingInvalid, cost_mapping, save_cost_mapping
from .evaluation import evaluate_period, rounded, text
from .export import PDF_TYPE, XLSX_TYPE, detail_xlsx, grid_pdf, grid_xlsx
from .models import KpiCostAccount, KpiDefinition, KpiThreshold
from .permissions import KPIS_MANAGE, KPIS_VIEW
from .presenter import (
    KpiParameterError,
    grid_body,
    parse_group,
    parse_period,
    parse_trend,
)
from .registry import KpiGroup, get_group
from .thresholds import ThresholdInvalid, remove_threshold, set_threshold

PARAMETERS = [
    OpenApiParameter("group", str, description="KPI group (default inventory)"),
    OpenApiParameter("preset", str, description="this_month, last_month, this_quarter, …"),
    OpenApiParameter("from", str, description="Custom period start (YYYY-MM-DD)"),
    OpenApiParameter("to", str, description="Custom period end (YYYY-MM-DD)"),
    OpenApiParameter("compare", str, description="previous, prior_year or none"),
    OpenApiParameter("trend", int, description="Trend periods 0–12"),
]


def _refused(error: KpiParameterError | ThresholdInvalid, code: str) -> Response:
    return Response(
        {"code": code, "field": error.field, "detail": error.message},
        status=status.HTTP_400_BAD_REQUEST,
    )


def _org() -> Any:
    """The request's organisation (set by the tenancy middleware for every ``o/<org>/`` route)."""
    return current_org()


def gate(request: Request, group: KpiGroup) -> None:
    """402 without the group's product; 403 without the group's extra permission."""
    require_feature(group.feature)
    if group.permission and not has_perm(request.user, _org(), group.permission):
        raise PermissionDenied(_("You don't have access to these KPIs."))


def _can_manage(request: Request) -> bool:
    return has_perm(request.user, _org(), KPIS_MANAGE.key)


def _definition(key: str) -> KpiDefinition:
    found = KpiDefinition.objects.filter(key=key, active=True).first()
    if found is None:
        raise KpiParameterError("key", _("There's no such KPI."))
    return found


def _grid(request: Request, *, trend: int | None = None, keys: list[str] | None = None,
          group: KpiGroup | None = None) -> dict[str, Any]:  # fmt: skip
    params = request.query_params
    group = group or parse_group(params)
    gate(request, group)
    period, compare, preset, mode = parse_period(params, current_org())
    return grid_body(
        current_org(), group, period, compare, preset=preset, compare_mode=mode,
        trend=parse_trend(params) if trend is None else trend, keys=keys,
        can_manage=_can_manage(request),
    )  # fmt: skip


def _detail(request: Request, key: str) -> dict[str, Any]:
    definition = _definition(key)
    group = get_group(definition.group)
    body = _grid(request, trend=12, keys=[key], group=group)
    kpi = body["kpis"][0]
    kpi["compare_inputs"] = []
    if body["compare"] is not None:
        import datetime as dt

        compare = evaluate_period(
            current_org(),
            group.code,
            dt.date.fromisoformat(body["compare"]["from"]),
            dt.date.fromisoformat(body["compare"]["to"]),
        )
        kpi["compare_inputs"] = compare["kpis"][key]["inputs"]
    return body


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


class KpiGridView(APIView):
    queryset = KpiThreshold._base_manager.none()

    @requires_permission(KPIS_VIEW.key)
    @requires_feature(CORE)  # gated by the KPI group's own feature key (gate)
    @extend_schema(
        operation_id="kpis_grid",
        summary="The KPI grid of a group: values, compare, change, thresholds, explainer, trend",
        parameters=PARAMETERS,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 402: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        try:
            return Response(_grid(request))
        except KpiParameterError as error:
            return _refused(error, "kpis.parameter")


class KpiExportView(APIView):
    queryset = KpiThreshold._base_manager.none()

    @requires_permission(KPIS_VIEW.key)
    @requires_feature(CORE)  # gated by the KPI group's own feature key (gate)
    @extend_schema(
        operation_id="kpis_export",
        summary="The KPI grid as XLSX or a Letter PDF",
        parameters=[*PARAMETERS, OpenApiParameter("type", str, description="xlsx or pdf")],
        responses={(200, XLSX_TYPE): OpenApiTypes.BINARY, (200, PDF_TYPE): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any) -> Any:
        kind = request.query_params.get("type") or "xlsx"
        if kind not in ("xlsx", "pdf"):
            return _refused(KpiParameterError("type", _("Choose xlsx or pdf.")), "kpis.parameter")
        try:
            body = _grid(request, trend=0)
        except KpiParameterError as error:
            return _refused(error, "kpis.parameter")
        organisation = _org()
        name = f"kpis-{body['group']['code']}-{body['period']['from']}-{body['period']['to']}"
        if kind == "pdf":
            language = (translation.get_language() or "en-ca").lower()
            response = HttpResponse(grid_pdf(body, organisation, language), content_type=PDF_TYPE)
        else:
            response = HttpResponse(grid_xlsx(body, organisation.name), content_type=XLSX_TYPE)
        response["Content-Disposition"] = f'attachment; filename="{name}.{kind}"'
        return response


class KpiDetailView(APIView):
    # Addressed by a platform KPI key (the same in every organisation), not an organisation row.
    queryset = KpiDefinition.objects.none()

    @requires_permission(KPIS_VIEW.key)
    @requires_feature(CORE)  # gated by the KPI group's own feature key (gate)
    @extend_schema(
        operation_id="kpis_detail",
        summary="One KPI: value, formula, inputs (period and compare), 12-period trend",
        parameters=PARAMETERS[1:5],
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, key: str) -> Response:
        try:
            return Response(_detail(request, key))
        except KpiParameterError as error:
            return _refused(error, "kpis.parameter")


class KpiDetailExportView(APIView):
    # Addressed by a platform KPI key (the same in every organisation), not an organisation row.
    queryset = KpiDefinition.objects.none()

    @requires_permission(KPIS_VIEW.key)
    @requires_feature(CORE)  # gated by the KPI group's own feature key (gate)
    @extend_schema(
        operation_id="kpis_detail_export",
        summary="One KPI's detail as XLSX (inputs, trend, formula)",
        parameters=PARAMETERS[1:5],
        responses={(200, XLSX_TYPE): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, key: str) -> Any:
        try:
            body = _detail(request, key)
        except KpiParameterError as error:
            return _refused(error, "kpis.parameter")
        response = HttpResponse(detail_xlsx(body["kpis"][0], body), content_type=XLSX_TYPE)
        name = f"kpi-{key.rsplit('.', 1)[-1]}-{body['period']['from']}-{body['period']['to']}"
        response["Content-Disposition"] = f'attachment; filename="{name}.xlsx"'
        return response


class KpiThresholdView(APIView):
    # Addressed by a platform KPI key (the same in every organisation), not an organisation row.
    queryset = KpiDefinition.objects.none()

    @requires_permission(KPIS_MANAGE.key)
    @requires_feature(CORE)  # gated by the KPI group's own feature key (gate)
    @extend_schema(
        operation_id="kpis_threshold_set",
        summary="Set the organisation's target and alert level for a KPI",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, key: str) -> Response:
        try:
            definition = _definition(key)
        except KpiParameterError as error:
            return _refused(error, "kpis.parameter")
        gate(request, get_group(definition.group))
        data = request.data if isinstance(request.data, dict) else {}
        try:
            row = set_threshold(
                current_org(), definition, data.get("target"), data.get("alert"), request.user
            )
        except ThresholdInvalid as error:
            return _refused(error, "kpis.threshold.invalid")
        places = definition.decimals
        return Response(
            {
                "id": str(row.public_id),
                "key": key,
                "target": text(rounded(Decimal(row.target), places)),
                "alert": text(rounded(Decimal(row.alert), places)),
            }
        )

    @requires_permission(KPIS_MANAGE.key)
    @requires_feature(CORE)  # gated by the KPI group's own feature key (gate)
    @extend_schema(
        operation_id="kpis_threshold_remove",
        summary="Remove the organisation's threshold of a KPI",
        responses={204: None},
    )
    def delete(self, request: Request, org: Any, key: str) -> Response:
        try:
            definition = _definition(key)
        except KpiParameterError as error:
            return _refused(error, "kpis.parameter")
        gate(request, get_group(definition.group))
        remove_threshold(current_org(), definition)
        return Response(status=status.HTTP_204_NO_CONTENT)
