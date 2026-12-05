"""Finance reports API (FN-05-T11), under ``/api/v1/o/<org>/finance/``.

The five finance reports themselves run in the K-01 report API like every report
(``GET reports/<slug>/run`` / ``export``, gated by ``finance.reports.read`` — 402 without the
Finance product) and the finance KPIs in the H-13 API (``GET analytics/kpis?group=finance``, gated
by the group's feature key ``finance.reports.read``). This module adds the tax-adjustment
suggestion of the side-by-side view (FN-05-T09, wireframe FN-05.3):

- ``GET tax-adjustments/penalty-interest?date_from=&date_to=`` — the not-deductible penalty
  interest of the period, the proposed tax-book lines and the journal already made for the period
  (permission ``reports.reports.view``, feature ``finance.reports.read``);
- ``POST tax-adjustments/penalty-interest`` ``{date_from, date_to}`` — creates the **draft**
  tax-adjustment journal (201) or returns the existing one (200); nothing to adjust → 409
  ``{code, detail}`` (permission ``accounting.journals.post``, feature ``finance.reports.write``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.ledger.permissions import JOURNALS_POST
from numo9.rbac.drf import requires_permission
from numo9.reports.permissions import REPORTS_VIEW
from numo9.tenancy.context import current_org

from .models import FinanceSettings

READ, WRITE = "finance.reports.read", "finance.reports.write"


def _day(value: Any, name: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise ValidationError({name: [_("Enter a date (YYYY-MM-DD).")]}) from None


def _period(data: Any) -> tuple[dt.date, dt.date]:
    start, end = _day(data.get("date_from"), "date_from"), _day(data.get("date_to"), "date_to")
    if end < start:
        raise ValidationError({"date_to": [_("The end date can't be before the start date.")]})
    return start, end


class PenaltyInterestAdjustmentView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_tax_adjustment_penalty_suggestion",
        summary="Not-deductible penalty interest of a period and the tax adjustment it needs",
        parameters=[
            OpenApiParameter("date_from", OpenApiTypes.DATE, required=True),
            OpenApiParameter("date_to", OpenApiTypes.DATE, required=True),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .reports.tax_adjustments import penalty_suggestion

        start, end = _period(request.query_params)
        return Response(penalty_suggestion(current_org(), start, end).as_dict())

    @requires_permission(JOURNALS_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_tax_adjustment_penalty_draft",
        summary="Create the draft tax-adjustment journal for the period's not-deductible interest",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .reports.tax_adjustments import (
            SuggestionRefused,
            create_penalty_draft,
            penalty_suggestion,
        )

        organisation = current_org()
        assert organisation is not None  # noqa: S101 — RequiresPermission answered 404 otherwise
        start, end = _period(request.data)
        try:
            entry, created = create_penalty_draft(organisation, start, end, user=request.user)
        except SuggestionRefused as refused:
            return Response(
                {"code": refused.code, "detail": str(refused)}, status=status.HTTP_409_CONFLICT
            )
        body = penalty_suggestion(organisation, start, end).as_dict()
        body["journal_url"] = f"/o/{organisation.public_id}/accounting/journals/{entry.public_id}"
        return Response(body, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
