"""Reports, read only (W-01-T18, K-01 / K-07): trial balance, profit and loss and balance sheet,
by book and date — the **same run** as the web app's report screen (``numo9.reports.runner
.report_body``: the same definitions, parameters, presets and cache), so a figure through the API
equals the figure on screen.

- ``GET /reports/trial-balance?as_of=&book=&date_from=``
- ``GET /reports/profit-and-loss?date_from=&date_to=&preset=&book=``
- ``GET /reports/balance-sheet?as_of=&preset=&book=``

``book`` is ``accounting`` (default) or ``tax`` (or ``side_by_side``, K-07-T14). The body:
``report``, ``params`` (as cleaned), ``columns`` (key, label), ``rows`` and ``totals`` (key,
label, kind, level, ``values`` aligned with ``columns``, amounts as strings) and ``alerts``.
"""

from __future__ import annotations

from typing import Any

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import require_feature, requires_feature
from numo9.rbac.drf import requires_permission
from numo9.reports.engine import ReportError, registry
from numo9.reports.permissions import REPORTS_VIEW
from numo9.reports.runner import report_body

from ..errors import problem_response
from ..views import PublicAPIView

ALLOWED = {
    "trial-balance": "trial_balance",
    "profit-and-loss": "profit_and_loss",
    "balance-sheet": "balance_sheet",
}
PARAMS = ("as_of", "date_from", "date_to", "preset", "book")


class ReportColumnSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    label = serializers.CharField()  # type: ignore[assignment]  # the label field


class ReportRowSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    label = serializers.CharField()  # type: ignore[assignment]  # the label field
    kind = serializers.CharField()
    level = serializers.IntegerField()
    values = serializers.ListField(child=serializers.CharField(allow_null=True))


class ReportSerializer(serializers.Serializer[Any]):
    report = serializers.CharField()
    params = serializers.DictField()
    columns = ReportColumnSerializer(many=True)
    rows = ReportRowSerializer(many=True)
    totals = ReportRowSerializer(many=True)
    alerts = serializers.ListField(child=serializers.DictField())


def public_body(body: dict[str, Any]) -> dict[str, Any]:
    def row(item: dict[str, Any]) -> dict[str, Any]:
        return {k: item[k] for k in ("key", "label", "kind", "level", "values")}

    return {
        "report": body["report"],
        "params": body["params"],
        "columns": body["columns"],
        "rows": [row(r) for r in body["rows"]],
        "totals": [row(r) for r in body["totals"]],
        "alerts": body.get("alerts", []),
    }


def run(organisation: Any, slug: str, query: Any) -> dict[str, Any]:
    definition = registry.get(ALLOWED[slug])
    require_feature(definition.feature)
    raw = {k: query.get(k) for k in PARAMS if query.get(k)}
    body = report_body(organisation, definition, raw, today=timezone.localdate())
    return public_body(body)


class ReportView(PublicAPIView):
    required_scope = "accounting:read"

    @requires_permission(REPORTS_VIEW.key)
    @requires_feature("accounting.reports.read")
    @extend_schema(
        operation_id="reports_get",
        summary="Trial balance, profit and loss or balance sheet — the web app's run",
        parameters=[
            OpenApiParameter("report", str, OpenApiParameter.PATH, enum=list(ALLOWED)),
            OpenApiParameter("as_of", str, description="YYYY-MM-DD (trial balance, balance sheet)"),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("preset", str),
            OpenApiParameter("book", str, enum=["accounting", "tax", "side_by_side"]),
        ],
        responses={200: ReportSerializer},
        tags=["Reports"],
    )
    def get(self, request: Request, report: str) -> Response:
        if report not in ALLOWED:
            from rest_framework.exceptions import NotFound

            raise NotFound
        try:
            body = run(self.require_principal().organisation, report, request.query_params)
        except ReportError as error:
            return problem_response(400, error.code, str(error), request)
        return Response(body)
