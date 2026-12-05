"""Export of the worker list (M-01-T11): CSV or XLSX of the list's visible columns.

The SIN and bank numbers are never exported — not even masked: there is no column for them, and
a request naming one (``columns=sin``) is ignored. The headers are the column labels the import
reads back (M-01-T15), so an exported file can be edited and imported. CSV is UTF-8 with a
byte-order mark (Excel opens accents correctly); XLSX cells are text, so ``0100`` keeps its
digits.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Iterable
from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .models import Worker

Value = Callable[[Worker], Any]

#: Exportable columns in list order: id → (label, value). No SIN, no bank details.
COLUMNS: dict[str, tuple[Any, Value]] = {
    "external_id": (gettext_lazy("External ID"), lambda w: w.external_id),
    "employee_number": (gettext_lazy("Employee number"), lambda w: w.employee_number),
    "legal_last_name": (gettext_lazy("Legal last name"), lambda w: w.legal_last_name),
    "legal_first_name": (gettext_lazy("Legal first name"), lambda w: w.legal_first_name),
    "preferred_name": (gettext_lazy("Preferred name"), lambda w: w.preferred_name),
    "type": (gettext_lazy("Type"), lambda w: w.get_type_display()),
    "status": (gettext_lazy("Status"), lambda w: w.get_status_display()),
    "province_of_employment": (
        gettext_lazy("Province of employment"),
        lambda w: w.province_of_employment,
    ),
    "email": (gettext_lazy("Email"), lambda w: w.email),
    "phone": (gettext_lazy("Phone"), lambda w: w.phone),
    "hire_date": (gettext_lazy("Hire date"), lambda w: w.hire_date),
    "termination_date": (gettext_lazy("Termination date"), lambda w: w.termination_date),
    "pay_method": (gettext_lazy("Pay method"), lambda w: w.get_pay_method_display()),
    "city": (gettext_lazy("City"), lambda w: w.city),
    "province": (gettext_lazy("Province"), lambda w: w.province),
    "postal_code": (gettext_lazy("Postal code"), lambda w: w.postal_code),
}
DEFAULT = (
    "employee_number",
    "legal_last_name",
    "legal_first_name",
    "type",
    "province_of_employment",
    "hire_date",
    "pay_method",
    "status",
)


def chosen(columns: str | None) -> list[str]:
    """The requested columns that exist (unknown ones — ``sin`` included — are dropped)."""
    wanted = [c.strip() for c in (columns or "").split(",") if c.strip()]
    picked = [c for c in wanted if c in COLUMNS]
    return picked or list(DEFAULT)


def table(workers: Iterable[Worker], columns: list[str]) -> tuple[list[str], list[list[str]]]:
    headers = [str(COLUMNS[c][0]) for c in columns]
    rows = []
    for worker in workers:
        row = []
        for column in columns:
            value = COLUMNS[column][1](worker)
            row.append("" if value is None else str(value))
        rows.append(row)
    return headers, rows


def as_csv(headers: list[str], rows: list[list[str]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    writer.writerows(rows)
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def as_xlsx(headers: list[str], rows: list[list[str]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    workbook = Workbook()
    sheet: Any = workbook.active
    sheet.title = str(_("Workers"))[:31]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in rows:
        sheet.append(row)
    for line in sheet.iter_rows(min_row=2):
        for cell in line:
            cell.number_format = "@"
    sheet.freeze_panes = "A2"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
