"""Tax-purpose statements API (K-08-T11), under ``/api/v1/o/<org>/reports/tax-statements/``.

- ``GET is`` / ``GET bs`` — the income statement / balance sheet for tax purposes:
  ``tax_year`` (required: the calendar year the tax year ends in, aligned with the financial
  year), ``view`` = ``tax`` (default) or ``side_by_side`` (Accounting · Adjustments · Tax),
  ``layout`` (a K-01 layout id of that statement, optional). Answers the report body (``report``,
  ``params``, ``columns``, ``rows``, ``totals``, ``alerts``, ``header``) and beside it
  ``tax_year`` (start, end, days, short), ``tax_line`` (the income-tax line and its computation
  summary — the info popover), ``stale`` (the out-of-date banner), ``explanations`` (row key →
  plain-language reasons), ``loss_carry_forward``, ``links`` (the G-08 computation and the CCA
  schedule); the income statement also ``adjustments`` (Schedule 1 categories with journals) and
  ``schedule1``; the balance sheet ``income_tax`` and ``ucc_reconciliation``; ``reconciled``
  (side by side: every line reconciles).

Feature ``tax.corporate.read`` (402 naming Tax without it); permission ``tax.corporate.view``.
400 ``{code, detail}`` with a ``reports.*`` code for a missing or bad parameter; 404 for an unknown
layout.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from typing import Any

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
from numo9.rbac.drf import requires_permission
from numo9.reports.engine import ReportError, registry

from .api import READ, current_org
from .permissions import CORPORATE_VIEW
from .statements import TAX_BS, TAX_IS, VIEWS

KINDS = {"is": TAX_IS, "bs": TAX_BS}


def statement_body(
    organisation: Any,
    report_id: str,
    raw: Mapping[str, Any],
    *,
    today: dt.date,
    layout: Any = None,
    language: str | None = None,
) -> dict[str, Any]:
    """The body the screen shows and the exports render (module docstring)."""
    from numo9.reports.header import report_header
    from numo9.reports.layouts import apply_layout
    from numo9.reports.parameters import DateRange
    from numo9.reports.runner import layout_summary

    definition: Any = registry.get(report_id)
    params = dict(layout.params) if layout is not None else {}
    params.update({k: raw[k] for k in ("tax_year", "view") if raw.get(k) not in (None, "")})
    if params.get("tax_year") in (None, ""):
        raise ReportError(_("Choose a tax year."), code="reports.param.required")
    result, data = definition.run_with_extras(organisation, params)
    body: dict[str, Any] = result.as_dict()
    if layout is not None:
        body["rows"] = [row.as_dict() for row in apply_layout(result, layout.config)]
        body["notes"] = layout.notes
        body["layout"] = layout_summary(layout)
    else:
        body["notes"] = ""
    for key, value in data.extras.items():
        if key != "alerts":
            body[key] = value
    year = data.tax_year
    body["tax_year"] = {
        "year": year,
        "start": data.start.isoformat(),
        "end": data.end.isoformat(),
        "days": (data.end - data.start).days + 1,
        "is_short": _is_short(organisation, year, data.start),
    }
    body["links"] = {"computation": f"tax/corporate/{year}", "cca": f"tax/cca/{year}"}
    book = "side_by_side" if result.params["view"] == "side_by_side" else "tax"
    period = DateRange(data.start, data.end) if report_id == TAX_IS else None
    body["header"] = report_header(
        organisation,
        title=str(definition.name),
        today=today,
        period=period,
        as_of=None if period is not None else data.end,
        book=book,
        language=language,
    ).as_dict()
    return body


def _is_short(organisation: Any, year: int, start: dt.date) -> bool:
    from .computation import year_dates

    return year_dates(organisation, year).is_short


def _layout(public_id: str, report_id: str) -> Any:
    from django.core.exceptions import ValidationError

    from numo9.reports.models import ReportLayout

    try:
        found = ReportLayout.objects.filter(
            public_id=public_id, report_id=report_id, deleted_at__isnull=True
        ).first()
    except (ValueError, ValidationError):
        found = None
    if found is None:
        raise NotFound(_("There's no such report layout."))
    return found


def refused(error: ReportError) -> Response:
    return Response({"code": error.code, "detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)


PARAMETERS = [
    OpenApiParameter(
        "tax_year", int, required=True, description="The calendar year the tax year ends in."
    ),
    OpenApiParameter(
        "view",
        str,
        enum=list(VIEWS),
        description="tax (default) or side_by_side — Accounting · Adjustments · Tax.",
    ),
    OpenApiParameter("layout", str, description="A K-01 layout of the statement (id)."),
]


class TaxStatementView(APIView):
    """``GET reports/tax-statements/is`` and ``…/bs`` (module docstring)."""

    @requires_permission(CORPORATE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="reports_tax_statement",
        summary="Income statement or balance sheet for tax purposes, with the income tax computed",
        parameters=PARAMETERS,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, kind: str) -> Response:
        report_id = KINDS[kind]
        query = request.query_params
        layout = _layout(query["layout"], report_id) if query.get("layout") else None
        try:
            body = statement_body(
                current_org(), report_id, query, today=timezone.localdate(), layout=layout
            )
        except ReportError as error:
            return refused(error)
        return Response(body)
