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

- ``GET is/export`` / ``GET bs/export`` (K-08-T13) — the same body as a file: ``file`` = ``pdf``
  (Letter, 1 in margins, the statement template of K-02-T14: display name and **legal name**
  centred over the title, grand totals double-ruled) or ``xlsx`` (amounts as numbers, totals as
  ``=SUM`` formulas where they add up). The file holds exactly the screen's rows — in the side-by-
  side view each line's explanation rows under it (the screen opens them on demand) — then the
  balance sheet's blocks (book value → UCC, losses carried forward) and the notices (draft
  estimate, out of date, no computation, software not advice) as notes. Filename
  ``<statement>-<tax year>[-side-by-side].<ext>``.

Feature ``tax.corporate.read`` (402 naming Tax without it); permission ``tax.corporate.view``.
400 ``{code, detail}`` with a ``reports.*`` code for a missing or bad parameter; 404 for an unknown
layout.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from django.http import HttpResponse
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


EXPORT_FILES = ("pdf", "xlsx")


def _row(
    key: str, label: str, kind: str, width: int, value: Any = None, level: int = 1
) -> dict[str, Any]:
    values: list[str | None] = [None] * width
    if value is not None and width:
        values[-1] = f"{Decimal(str(value)):.2f}"
    return {
        "key": key,
        "label": label,
        "kind": kind,
        "level": level,
        "values": values,
        "drill": None,
    }


def export_body(body: dict[str, Any]) -> dict[str, Any]:
    """The screen's body as the exports print it (module docstring): same rows and values, the
    explanation rows under their lines (side by side), the balance sheet's blocks, the notices as
    notes."""
    from numo9.documents.formatting import format_money

    width = len(body["columns"])
    side = body["params"].get("view") == "side_by_side"
    rows: list[dict[str, Any]] = []
    for row in body["rows"]:
        rows.append(row)
        if not side or row["key"] == "income_tax":
            continue
        for entry in body.get("explanations", {}).get(row["key"], []):
            line = (
                f" · {_('line %(number)s') % {'number': entry['schedule1_line']}}"
                if entry.get("schedule1_line")
                else ""
            )
            text = f"{entry['label']}{line} — {entry['text']} ({format_money(entry['amount'])})"
            rows.append(
                {
                    "key": f"explain:{row['key']}:{entry['category']}",
                    "label": text,
                    "kind": "text",
                    "level": int(row.get("level") or 0) + 2,
                    "values": [],
                    "drill": None,
                }
            )
    ucc = body.get("ucc_reconciliation")
    if ucc is not None:
        rows.append(
            _row(
                "block:ucc", str(_("Capital assets — book value to UCC")), "section", width, level=0
            )
        )
        for key, label in (
            ("accounting_nbv", _("Accounting net book value")),
            ("book_amortization_removed", _("+ Book amortization removed")),
            ("cca_claimed", _("+ Capital cost allowance claimed")),
            ("tax_carrying_amount", _("= Tax-book carrying amount")),
            ("ucc_total", _("UCC at year end (Schedule 8)")),
            ("difference", _("Difference (not in a CCA pool)")),
        ):
            rows.append(_row(f"ucc:{key}", str(label), "row", width, ucc[key]))
    losses = body.get("loss_carry_forward")
    if losses is not None and body["report"] == TAX_BS:
        rows.append(
            _row(
                "block:losses",
                str(_("Non-capital losses carried forward")),
                "section",
                width,
                level=0,
            )
        )
        for item in losses["rows"]:
            label = _("%(year)s: created %(created)s, applied %(applied)s, expires %(expires)s") % {
                "year": item["loss_year"],
                "created": format_money(item["created"]),
                "applied": format_money(item["applied"]),
                "expires": item["expires"],
            }
            rows.append(
                _row(f"loss:{item['loss_year']}", str(label), "row", width, item["remaining"])
            )
        rows.append(
            _row(
                "loss:available",
                str(_("Available at the year end")),
                "row",
                width,
                losses["available"],
            )
        )
    notes = [a["message"] for a in body.get("alerts", []) if a.get("level") in ("error", "warning")]
    notes.append(
        str(
            _(
                "Numo9 provides software, not tax advice: the income tax comes from the corporate "
                "tax computation your accountant confirms."
            )
        )
    )
    return {
        **body,
        "rows": rows,
        "totals": [],
        "notes": "\n".join([*filter(None, [body.get("notes")]), *notes]),
    }


def export_filename(body: dict[str, Any], fmt: str) -> str:
    import re

    base = re.sub(r"[^a-z0-9]+", "-", str(body["header"]["title"]).lower()).strip("-")
    side = "-side-by-side" if body["params"].get("view") == "side_by_side" else ""
    return f"{base}-{body['tax_year']['year']}{side}.{fmt}"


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


class TaxStatementExportView(APIView):
    """``GET reports/tax-statements/is/export`` and ``…/bs/export`` (module docstring)."""

    @requires_permission(CORPORATE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="reports_tax_statement_export",
        summary="The tax-purpose statement as PDF or XLSX — the same figures as the screen",
        parameters=[
            OpenApiParameter("file", str, enum=list(EXPORT_FILES), required=True),
            *PARAMETERS,
        ],
        responses={200: bytes, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, kind: str) -> Response | HttpResponse:
        from numo9.reports.exports import export_report

        report_id = KINDS[kind]
        query = request.query_params
        fmt = query.get("file") or ""
        if fmt not in EXPORT_FILES:
            return refused(ReportError("file must be pdf or xlsx.", code="reports.export.format"))
        layout = _layout(query["layout"], report_id) if query.get("layout") else None
        try:
            body = statement_body(
                current_org(), report_id, query, today=timezone.localdate(), layout=layout
            )
            _name, content_type, content = export_report(export_body(body), fmt)
        except ReportError as error:
            return refused(error)
        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{export_filename(body, fmt)}"'
        return response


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
