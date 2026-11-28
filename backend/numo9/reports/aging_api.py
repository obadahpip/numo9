"""Aging API (K-03), under ``/api/v1/o/<org>/reports/aging/``.

- ``GET`` / ``PUT reports/aging/settings`` — the organisation's aging buckets and basis (K-03-T06):
  ``{"buckets": [30, 60, 90], "basis": "due_date", "columns": [{"key", "label"}]}``; ``PUT`` with
  ``buckets`` (whole days, increasing — a list or ``"30,60,90"``) and / or ``basis``
  (``due_date`` / ``invoice_date``). The aged receivables and payables reports use them when a run
  names none. Reading needs ``reports.reports.view``; changing ``organisation.settings.manage``;
  both are gated by ``accounting.reports.read`` (402 outside the package). A bad value is a 400
  with ``reports.aging.edges`` / ``reports.aging.basis``; the change is audited.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .aging import BASES, buckets_from, org_aging, parse_edges
from .engine import ReportError
from .permissions import REPORTS_VIEW

FEATURE = "accounting.reports.read"
SETTINGS_MANAGE = "organisation.settings.manage"


def settings_body(organisation: Any) -> dict[str, Any]:
    edges, basis = org_aging(organisation)
    return {
        "buckets": list(edges),
        "basis": basis,
        "columns": [{"key": b.key, "label": b.label} for b in buckets_from(edges)],
    }


def _refused(error: ReportError) -> Response:
    return Response({"code": error.code, "detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)


class AgingSettingsView(APIView):
    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(
        operation_id="reports_aging_settings",
        summary="The organisation's aging buckets and basis",
        responses={200: dict},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(settings_body(current_org()))

    @requires_permission(SETTINGS_MANAGE)
    @requires_feature(FEATURE)
    @extend_schema(
        operation_id="reports_aging_settings_update",
        summary="Change the organisation's aging buckets and basis",
        request=dict,
        responses={200: dict},
    )
    def put(self, request: Request, org: Any) -> Response:
        from .models import AgingSettings

        organisation = current_org()
        data = request.data if isinstance(request.data, dict) else {}
        edges, basis = org_aging(organisation)
        try:
            if "buckets" in data:
                raw = data["buckets"]
                if isinstance(raw, list):
                    if not all(isinstance(v, int) and not isinstance(v, bool) for v in raw):
                        raise ReportError(
                            _("Aging buckets are whole days, increasing, e.g. 30, 60, 90."),
                            code="reports.aging.edges",
                        )
                    edges = tuple(raw)
                    buckets_from(edges)
                else:
                    edges = parse_edges(str(raw or ""))
            if "basis" in data:
                basis = str(data["basis"])
                if basis not in BASES:
                    raise ReportError(
                        _("Age by due date or invoice date."), code="reports.aging.basis"
                    )
        except ReportError as error:
            return _refused(error)
        found = AgingSettings.objects.filter(organisation=organisation).first()
        if found is None:
            found = AgingSettings(organisation=organisation)
        found.buckets = list(edges)
        found.basis = basis
        found.save()
        return Response(settings_body(organisation))
