"""Return exports (G-03-T13; QST and XLSX G-04-T10): the worksheet's lines as a PDF (Letter,
1-inch margins, the A-10 document baseline), a CSV of line values to key into CRA My Business
Account / NETFILE or Revenu Québec's My Account, and an XLSX workbook — the same lines, labels
and amounts as the screen, for the GST/HST and the QST return alike (the lines and their labels
come from ``return_lines.layout``, as the API's do).

``render_csv(tax_return, locale)`` → ``line,label,amount`` rows (cents, a dot as the decimal
mark: what NETFILE takes); ``render_xlsx(tax_return, locale)`` → the same rows under a heading
block, amounts as numbers (``#,##0.00``), totals bold; ``render_pdf(tax_return, locale)`` → the
printable worksheet with the registration, the period, the method, the status (and the
confirmation number once filed); a QST return also names its form edition.
"""

from __future__ import annotations

import csv
import io
import re
from decimal import Decimal
from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _

from numo9.documents.formatting import format_date, format_money

from .return_lines import LINES, TOTAL_LINES, layout

__all__ = [
    "LINES",
    "TOTAL_LINES",
    "filename",
    "render_csv",
    "render_pdf",
    "render_xlsx",
    "rows",
]

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _lines(tax_return: Any, locale: str) -> list[dict[str, Any]]:
    values = tax_return.lines or {}
    with translation.override(locale):
        return [
            {**line, "amount": str(values.get(line["line"], "0.00"))}
            for line in layout(tax_return.period)
        ]


def rows(tax_return: Any, locale: str = "en-ca") -> list[tuple[str, str, str]]:
    return [(r["line"], r["label"], r["amount"]) for r in _lines(tax_return, locale)]


def _is_qst(tax_return: Any) -> bool:
    return bool(tax_return.registration.type == "qst")


def render_csv(tax_return: Any, locale: str = "en-ca") -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    with translation.override(locale):
        writer.writerow([_("Line"), _("Description"), _("Amount")])
    for row in rows(tax_return, locale):
        writer.writerow(row)
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def _heading(tax_return: Any, locale: str) -> list[tuple[str, str]]:
    """The heading block of the XLSX (label, value), in the active language."""
    period = tax_return.period
    out = [
        (
            _("QST return") if _is_qst(tax_return) else _("GST/HST return"),
            tax_return.organisation.name,
        ),
        (
            _("QST number") if _is_qst(tax_return) else _("Business number"),
            tax_return.registration.number,
        ),
        (
            _("Reporting period"),
            f"{format_date(period.start, locale)} – {format_date(period.end, locale)}",
        ),
        (_("Due"), format_date(period.due_date, locale)),
        (_("Method"), str(tax_return.get_method_display())),
        (_("Status"), f"{tax_return.get_status_display()} · v{tax_return.version}"),
    ]
    if tax_return.confirmation_no:
        out.append((_("Confirmation number"), tax_return.confirmation_no))
    return out


def render_xlsx(tax_return: Any, locale: str = "en-ca") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    from numo9.audit.exports import _safe

    lines = _lines(tax_return, locale)
    with translation.override(locale):
        book = Workbook()
        sheet = book.active
        title = _("QST return") if _is_qst(tax_return) else _("GST/HST return")
        sheet.title = re.sub(r"[\[\]:*?/\\]", "-", title)[:31]  # Excel forbids these
        for label, value in _heading(tax_return, locale):
            sheet.append([label, _safe(value)])
            sheet.cell(row=sheet.max_row, column=1).font = Font(bold=True)
        sheet.append([])
        sheet.append([_("Line"), _("Description"), _("Amount")])
        for cell in sheet[sheet.max_row]:
            cell.font = Font(bold=True)
        for line in lines:
            sheet.append([line["line"], _safe(line["label"]), Decimal(line["amount"])])
            row = sheet.max_row
            sheet.cell(row=row, column=3).number_format = "#,##0.00"
            if line["total"]:
                for column in (1, 2, 3):
                    sheet.cell(row=row, column=column).font = Font(bold=True)
        sheet.column_dimensions["B"].width = 60
        sheet.column_dimensions["C"].width = 16
        out = io.BytesIO()
        book.save(out)
    return out.getvalue()


def render_pdf(tax_return: Any, locale: str = "en-ca") -> bytes:
    from numo9.documents.pdf import render_pdf as to_pdf

    from .return_forms import form_for_period

    period = tax_return.period
    registration = tax_return.registration
    lines = _lines(tax_return, locale)
    with translation.override(locale):
        form = form_for_period(period) if _is_qst(tax_return) else None
        context = {
            "kind": registration.type,
            "issuer": {"legal_name": tax_return.organisation.name},
            "number": registration.number,
            "form": f"{form.code} ({form.edition})" if form is not None else "",
            "start": format_date(period.start, locale),
            "end": format_date(period.end, locale),
            "due": format_date(period.due_date, locale),
            "method": tax_return.get_method_display(),
            "status": tax_return.get_status_display(),
            "version": tax_return.version,
            "confirmation_no": tax_return.confirmation_no,
            "filed_on": format_date(tax_return.filed_on, locale) if tax_return.filed_on else "",
            "lines": [
                {
                    "line": line["line"],
                    "label": line["label"],
                    "amount": format_money(line["amount"], locale),
                    "total": line["total"],
                }
                for line in lines
            ],
        }
        return to_pdf("tax/return.html", context, locale=locale)


def filename(tax_return: Any, fmt: str) -> str:
    period = tax_return.period
    span = f"{period.start:%Y-%m-%d}-{period.end:%Y-%m-%d}"
    stem = "qst-return" if _is_qst(tax_return) else "gst-hst-return"
    return f"{stem}-{span}-v{tax_return.version}.{fmt}"
