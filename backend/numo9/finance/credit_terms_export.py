"""Credit terms & interest exports (FN-04-T12/T15, wireframe FN-04.4 "Export"): the table of a
tab — discounts captured / missed (by supplier, customer or month), interest charged / received —
as CSV or XLSX, from the same payload the screen shows (``discount_analytics`` /
``interest_analytics`` ``as_dict``). Text a spreadsheet could run as a formula is neutralised.
"""

from __future__ import annotations

import csv
import io
from decimal import Decimal
from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _

from numo9.audit.exports import CONTENT_TYPES, _safe

TABS = ("captured", "missed", "charged", "received")
FORMATS = ("csv", "xlsx")


def table(tab: str, payload: dict[str, Any]) -> tuple[list[str], list[list[Any]]]:
    """(headers, rows incl. the total row) of a tab's payload."""
    groups = payload["groups"]
    if tab in ("captured", "missed"):
        head = [
            _("Month") if payload["group_by"] == "month" else _("Contact"),
            _("Captured (count)"),
            _("Captured"),
            _("Missed (count)"),
            _("Missed"),
            _("Captured share (%)"),
        ]
        rows: list[list[Any]] = [
            [
                g["label"],
                g["captured_count"],
                Decimal(g["captured"]),
                g["missed_count"],
                Decimal(g["missed"]),
                Decimal(g["share"]) if g["share"] is not None else None,
            ]
            for g in groups
        ]
        rows.append(
            [
                _("Total"),
                payload["captured_count"],
                Decimal(payload["captured"]),
                payload["missed_count"],
                Decimal(payload["missed"]),
                Decimal(payload["share"]) if payload["share"] is not None else None,
            ]
        )
        return [str(h) for h in head], rows
    received = tab == "received"
    head = [
        _("Supplier") if received else _("Customer"),
        _("Interest bills") if received else _("Interest invoices"),
        _("Records") if received else _("Invoices charged"),
        _("Amount"),
    ]
    if received:
        head.append(_("Not deductible"))
    rows = []
    for g in groups:
        row = [g["label"], g["documents"], g["items"], Decimal(g["amount"])]
        if received:
            row.append(Decimal(g["non_deductible"]))
        rows.append(row)
    total = [_("Total"), payload["documents"], payload["items"], Decimal(payload["total"])]
    if received:
        total.append(Decimal(payload["non_deductible"]))
    rows.append(total)
    return [str(h) for h in head], rows


def export(tab: str, payload: dict[str, Any], fmt: str, locale: str) -> tuple[bytes, str, str]:
    """(file bytes, content type, file name)."""
    with translation.override(locale):
        head, rows = table(tab, payload)
        name = f"credit-terms-{tab}-{payload['date_from']}-{payload['date_to']}.{fmt}"
        if fmt == "csv":
            out = io.StringIO()
            writer = csv.writer(out)
            writer.writerow(head)
            for row in rows:
                writer.writerow(["" if c is None else _safe(c) for c in row])
            return ("﻿" + out.getvalue()).encode("utf-8"), CONTENT_TYPES["csv"], name
        from openpyxl import Workbook
        from openpyxl.styles import Font

        book = Workbook()
        sheet = book.active
        sheet.title = str(_("Credit terms"))[:31]
        sheet.append(head)
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for row in rows:
            sheet.append([_safe(c) for c in row])
        for cell in sheet[sheet.max_row]:
            cell.font = Font(bold=True)
        buffer = io.BytesIO()
        book.save(buffer)
        return buffer.getvalue(), CONTENT_TYPES["xlsx"], name
