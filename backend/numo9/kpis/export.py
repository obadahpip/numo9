"""KPI exports (H-13-T08): the grid as XLSX or PDF, one KPI's detail as XLSX.

``grid_xlsx(body, organisation_name)`` — sheet "KPIs": section, KPI, value, unit, compare, change,
status, target, alert, reason (n/a), formula key, version, default flag, expression; sheet
"Inputs": KPI, symbol, data source, label, unit, value; sheet "About": the period, compare
period and time of the figures. Values are numbers (n/a cells say "n/a").

``grid_pdf(body, organisation, language)`` — a Letter PDF (WeasyPrint, the document baseline):
one table per section — KPI, period, compare, change, status in words, formula (default or
client version); n/a rows carry their reason.

``detail_xlsx(kpi, period, compare)`` — one KPI: its inputs in the period and the compare period,
the trend values, the formula and the threshold.
"""

from __future__ import annotations

import io
from decimal import Decimal
from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _

from .presenter import display

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF_TYPE = "application/pdf"


def _num(value: str | None) -> Any:
    return float(Decimal(value)) if value is not None else _("n/a")


def _formula_text(kpi: dict[str, Any]) -> str:
    formula = kpi.get("formula") or {}
    if not formula:
        return _("No formula")
    kind = _("Numo9 default") if formula.get("is_default") else _("Client formula")
    return _("%(kind)s · version %(version)s") % {"kind": kind, "version": formula["version"]}


def _period_line(body: dict[str, Any]) -> str:
    period = body["period"]
    return _("Period: %(start)s to %(end)s") % {"start": period["from"], "end": period["to"]}


def _compare_line(body: dict[str, Any]) -> str:
    compare = body.get("compare")
    if not compare:
        return ""
    return _("Compared with: %(start)s to %(end)s") % {
        "start": compare["from"],
        "end": compare["to"],
    }


def _sections(body: dict[str, Any]) -> list[tuple[str, list[dict[str, Any]]]]:
    labels = {s["code"]: s["label"] for s in body["group"]["sections"]}
    out: list[tuple[str, list[dict[str, Any]]]] = []
    for code in labels:
        rows = [k for k in body["kpis"] if k["section"] == code]
        if rows:
            out.append((labels[code], rows))
    return out


def grid_xlsx(body: dict[str, Any], organisation_name: str) -> bytes:
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = _("KPIs")[:31]
    sheet.append(
        [
            _("Section"), _("KPI"), _("Value"), _("Unit"), _("Compare"), _("Change"),
            _("Status"), _("Target"), _("Alert level"), _("Reason"), _("Formula key"),
            _("Version"), _("Formula"), _("Expression"),
        ]
    )  # fmt: skip
    inputs = book.create_sheet(_("Inputs")[:31])
    inputs.append([_("KPI"), _("Symbol"), _("Data source"), _("Label"), _("Unit"), _("Value")])
    for section, rows in _sections(body):
        for kpi in rows:
            formula = kpi.get("formula") or {}
            threshold = kpi.get("threshold") or {}
            compare = kpi.get("compare") or {}
            sheet.append(
                [
                    section,
                    kpi["name"],
                    _num(kpi["value"]),
                    kpi["unit"],
                    _num(compare.get("value")) if compare else "",
                    _num(kpi["change"]) if kpi["change"] is not None else "",
                    kpi["status_label"],
                    _num(threshold["target"]) if threshold else "",
                    _num(threshold["alert"]) if threshold else "",
                    kpi["message"] or "",
                    formula.get("key", ""),
                    formula.get("version", ""),
                    _formula_text(kpi),
                    formula.get("expression", ""),
                ]
            )
            for row in kpi["inputs"]:
                inputs.append(
                    [
                        kpi["name"],
                        row["name"],
                        row["source"] or "",
                        row["label"],
                        row["unit"],
                        _num(row["value"]),
                    ]  # fmt: skip
                )
    sheet.freeze_panes = "A2"
    about = book.create_sheet(_("About")[:31])
    for line in (
        _("Management KPIs — %(group)s") % {"group": body["group"]["label"]},
        organisation_name,
        _period_line(body),
        _compare_line(body),
        _("Figures as of %(time)s") % {"time": body["computed_at"]},
    ):
        if line:
            about.append([line])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def grid_context(body: dict[str, Any], organisation: Any, language: str) -> dict[str, Any]:
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    with org_context(organisation), translation.override(language):
        settings = get_settings(organisation)
        name = settings.display_name or organisation.name
        sections = []
        for label, rows in _sections(body):
            sections.append(
                {
                    "label": label,
                    "rows": [
                        {
                            "name": kpi["name"],
                            "reason": kpi["message"],
                            "value": display(kpi["value"], kpi["unit"]),
                            "compare": display((kpi.get("compare") or {}).get("value"), kpi["unit"])
                            if kpi.get("compare")
                            else "",
                            "change": kpi["change"] if kpi["change"] is not None else "—",
                            "status": kpi["status_label"],
                            "expression": (kpi.get("formula") or {}).get("expression", ""),
                            "formula": _formula_text(kpi),
                        }
                        for kpi in rows
                    ],
                }
            )
        return {
            "title": _("Management KPIs — %(group)s") % {"group": body["group"]["label"]},
            "organisation": name,
            "period_line": _period_line(body),
            "compare_line": _compare_line(body),
            "computed_line": _("Figures as of %(time)s") % {"time": body["computed_at"][:16]},
            "sections": sections,
            "issuer": {"legal_name": settings.legal_name or name},
        }


def grid_pdf(body: dict[str, Any], organisation: Any, language: str = "en-ca") -> bytes:
    from numo9.documents.pdf import render_pdf

    return render_pdf(
        "kpis/kpi_pack.html", grid_context(body, organisation, language), locale=language
    )


def detail_xlsx(kpi: dict[str, Any], body: dict[str, Any]) -> bytes:
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = _("Detail")[:31]
    formula = kpi.get("formula") or {}
    for label, value in (
        (_("KPI"), kpi["name"]),
        (_("Period"), _period_line(body)),
        (_("Value"), _num(kpi["value"])),
        (_("Reason"), kpi["message"] or ""),
        (_("Compare"), _num((kpi.get("compare") or {}).get("value")) if kpi.get("compare") else ""),
        (_("Formula"), _formula_text(kpi)),
        (_("Expression"), formula.get("expression", "")),
        (_("Source"), formula.get("source_note", "")),
    ):
        sheet.append([label, value])
    sheet.append([])
    sheet.append([_("Symbol"), _("Data source"), _("Label"), _("Unit"), _("This period"),
                  _("Compare")])  # fmt: skip
    compare_inputs = {row["name"]: row["value"] for row in kpi.get("compare_inputs") or []}
    for row in kpi["inputs"]:
        sheet.append(
            [
                row["name"],
                row["source"] or "",
                row["label"],
                row["unit"],
                _num(row["value"]),
                _num(compare_inputs.get(row["name"])) if compare_inputs else "",
            ]  # fmt: skip
        )
    trend = book.create_sheet(_("Trend")[:31])
    trend.append([_("From"), _("To"), _("Value")])
    for point in kpi["trend"]:
        trend.append([point["from"], point["to"], _num(point["value"])])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
