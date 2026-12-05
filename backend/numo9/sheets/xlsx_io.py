"""XLSX import and export of working papers (L-04).

**Import** — ``import_xlsx(organisation, data, name, user)`` reads an Excel workbook with openpyxl
(twice: the formulas, and the values Excel cached) into a new workbook:

- every worksheet becomes a tab (chart sheets are skipped); names follow the tab rules (characters
  ``: \\ / ? * [ ]`` become ``-``, 31 characters, unique) and formulas naming a renamed sheet are
  rewritten;
- cells: numbers, text, booleans; dates and times become date serials with the ``date`` format;
  formulas are kept when the Numo9 formula language reads them (spec: sheets-formula-language.md)
  and every function they call exists — their values are then recalculated by the server;
- number formats map to Numo9's (``currency`` for a currency symbol, ``percent``, ``date`` for a
  date format, ``text`` for ``@``, ``number`` for a numeric pattern, otherwise ``general``);
  comments, merged ranges, column widths (Excel characters → pixels) and freeze panes are kept;
- **unsupported formulas are reported, never silently dropped** (L-04-T02): a formula that doesn't
  parse (array formulas, ``A:A`` columns, 3-D references, defined names…) or calls a function
  Numo9 doesn't have keeps the value Excel cached, gets a comment naming the original formula, and
  is listed in the report (tab, cell, formula, ``reason`` — ``functions`` with the missing names,
  ``syntax``, ``array`` or ``too_long``);
- limits: 50 tabs, 10,000 rows × 200 columns, 50,000 filled cells per tab — anything beyond is
  left out and listed in ``truncated``.

**Export** — L-04-T03.
"""

from __future__ import annotations

import datetime as dt
import io
import re
from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from .cells import (
    MAX_COLS,
    MAX_COMMENT,
    MAX_FILLED_CELLS,
    MAX_FORMULA,
    MAX_ROWS,
    MAX_TEXT,
    address,
)
from .formula.functions import FUNCTIONS
from .formula.parser import Call, ParseError, parse
from .models import MAX_TABS, CellData, SheetsError, Workbook, Worksheet

EXCEL_EPOCH = dt.datetime(1899, 12, 30)
FORBIDDEN = re.compile(r"[:\\/?*\[\]]")
#: Pixels per Excel character width (Calibri 11: 7 px, plus 5 px padding).
PX_PER_CHAR = 7
PX_PADDING = 5


@dataclass
class ImportResult:
    workbook: Workbook
    unsupported: list[dict[str, Any]] = field(default_factory=list)
    truncated: list[str] = field(default_factory=list)

    def report(self) -> dict[str, Any]:
        return {"unsupported": self.unsupported, "truncated": self.truncated}


# ---- import ----------------------------------------------------------------------------------


def tab_name(raw: str, taken: set[str]) -> str:
    """An Excel sheet name as a valid, unique Numo9 tab name."""
    name = FORBIDDEN.sub("-", str(raw or "")).strip().strip("'").strip() or "Sheet"
    name = name[:31].rstrip("'").strip() or "Sheet"
    candidate, number = name, 2
    while candidate.lower() in taken:
        suffix = f" ({number})"
        candidate = name[: 31 - len(suffix)] + suffix
        number += 1
    taken.add(candidate.lower())
    return candidate


def number_format(fmt: str, is_date: bool) -> str | None:
    """openpyxl's ``number_format`` → a Numo9 format (None: general)."""
    fmt = (fmt or "").strip()
    if not fmt or fmt.lower() == "general":
        return None
    if is_date:
        return "date"
    if fmt == "@":
        return "text"
    if "%" in fmt:
        return "percent"
    if any(symbol in fmt for symbol in ("$", "€", "£", "¥")) or "[$" in fmt:
        return "currency"
    if "0" in fmt or "#" in fmt:
        return "number"
    return None


def _serial(value: dt.datetime | dt.date | dt.time) -> float:
    if isinstance(value, dt.datetime):
        delta = value - EXCEL_EPOCH
    elif isinstance(value, dt.date):
        delta = dt.datetime(value.year, value.month, value.day) - EXCEL_EPOCH
    else:
        return (value.hour * 3600 + value.minute * 60 + value.second) / 86400
    return delta.days + delta.seconds / 86400


def _literal(value: Any) -> tuple[Any, str | None]:
    """A cell value as a Numo9 literal and a format forced by its type."""
    if isinstance(value, bool):
        return value, None
    if isinstance(value, dt.datetime | dt.date | dt.time):
        return _serial(value), "date"
    if isinstance(value, int | float):
        return float(value), None
    if value is None:
        return None, None
    return str(value)[:MAX_TEXT], None


def unsupported_reason(formula: str) -> tuple[str, list[str]] | None:
    """Why the Numo9 engine can't run ``formula`` (None: it can)."""
    if len(formula) > MAX_FORMULA:
        return "too_long", []
    try:
        node = parse(formula)
    except ParseError:
        return "syntax", []
    missing: list[str] = []
    stack: list[Any] = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, Call):
            if current.name not in FUNCTIONS and current.name not in missing:
                missing.append(current.name)
            stack.extend(current.args)
        else:
            for name in ("operand", "left", "right"):
                child = getattr(current, name, None)
                if child is not None:
                    stack.append(child)
    return ("functions", sorted(missing)) if missing else None


def _formula_text(value: Any) -> str | None:
    if isinstance(value, str) and value.startswith("=") and len(value) > 1:
        return value
    return None


def import_xlsx(organisation: Any, data: bytes, name: str, user: Any = None) -> ImportResult:
    """A new workbook from an XLSX file (module docstring)."""
    import openpyxl
    from openpyxl.worksheet.formula import ArrayFormula, DataTableFormula

    from .instantiate import _free_name
    from .tabs import refresh_values, rename_references

    try:
        formulas = openpyxl.load_workbook(io.BytesIO(data), data_only=False)
        cached = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    except Exception as error:  # noqa: BLE001 — openpyxl raises many kinds for a bad package
        raise SheetsError.on(
            "file",
            _("%(name)s can't be read as an Excel workbook.") % {"name": name},
            "sheets.import.unreadable",
        ) from error
    sheets = list(formulas.worksheets)[:MAX_TABS]
    if not sheets:
        raise SheetsError.on(
            "file", _("%(name)s has no worksheet.") % {"name": name}, "sheets.import.empty"
        )
    stem = re.sub(r"\.xlsx$", "", str(name or "Imported sheet"), flags=re.IGNORECASE).strip()
    result_unsupported: list[dict[str, Any]] = []
    truncated: list[str] = []
    if len(formulas.worksheets) > MAX_TABS:
        truncated.append(_("Only the first %(max)s worksheets were imported.") % {"max": MAX_TABS})
    taken: set[str] = set()
    names = {ws.title: tab_name(ws.title, taken) for ws in sheets}
    renamed = {old: new for old, new in names.items() if old != new}

    tabs: list[dict[str, Any]] = []
    for ws in sheets:
        values = cached[ws.title]
        tab = names[ws.title]
        cells: dict[str, Any] = {}
        outside = 0
        for (row, col), cell in sorted(ws._cells.items()):  # noqa: SLF001 — sparse, fast
            raw = cell.value
            comment = cell.comment
            if raw is None and comment is None:
                continue
            if row > MAX_ROWS or col > MAX_COLS:
                outside += 1
                continue
            if len(cells) >= MAX_FILLED_CELLS:
                outside += 1
                continue
            where = address(row, col)
            stored: dict[str, Any] = {}
            fmt = number_format(cell.number_format, bool(cell.is_date))
            formula = None
            if isinstance(raw, ArrayFormula | DataTableFormula):
                formula = str(getattr(raw, "text", "") or "=")
                reason: tuple[str, list[str]] | None = ("array", [])
            else:
                formula = _formula_text(raw) if cell.data_type == "f" else None
                if formula is not None:
                    for old, new in renamed.items():
                        formula = rename_references(formula, old, new)
                reason = unsupported_reason(formula) if formula else None
            if formula and reason is None:
                stored["f"] = formula
            else:
                value, forced = _literal(values[where].value if formula else raw)
                if value is not None and value != "":
                    stored["v"] = value
                fmt = fmt or forced
                if formula and reason is not None:
                    result_unsupported.append(
                        {
                            "tab": tab,
                            "cell": where,
                            "formula": formula,
                            "reason": reason[0],
                            "functions": reason[1],
                        }
                    )
            if fmt:
                stored["z"] = fmt
            notes = []
            if comment is not None and str(comment.text or "").strip():
                notes.append(str(comment.text).strip())
            if formula and reason is not None:
                notes.append(
                    _("Imported from Excel: %(formula)s isn't supported, its value is kept.")
                    % {"formula": formula[:500]}
                )
            if notes:
                author = str(getattr(comment, "author", "") or "") if comment is not None else ""
                stored["c"] = {"text": "\n".join(notes)[:MAX_COMMENT], "by": author[:100]}
            if not stored:
                continue
            if set(stored) == {"v"} and not isinstance(stored["v"], dict):
                cells[where] = stored["v"]
            else:
                cells[where] = stored
        if outside:
            truncated.append(
                _("%(tab)s: %(count)s cells outside 10,000 rows × 200 columns or past 50,000 cells")
                % {"tab": tab, "count": outside}
            )
        widths: dict[str, int] = {}
        for letters, dim in ws.column_dimensions.items():
            if dim.width and getattr(dim, "customWidth", False):
                px = round(float(dim.width) * PX_PER_CHAR + PX_PADDING)
                widths[letters] = max(24, min(1000, px))
        merges = [
            str(r)
            for r in ws.merged_cells.ranges
            if r.max_row <= MAX_ROWS and r.max_col <= MAX_COLS
        ][:500]
        frozen_rows = frozen_cols = 0
        if ws.freeze_panes:
            from openpyxl.utils.cell import column_index_from_string, coordinate_from_string

            letters, row_no = coordinate_from_string(str(ws.freeze_panes))
            frozen_rows, frozen_cols = row_no - 1, column_index_from_string(letters) - 1
        tabs.append(
            {
                "name": tab,
                "cells": cells,
                "col_widths": widths,
                "merges": merges,
                "frozen_rows": min(frozen_rows, MAX_ROWS),
                "frozen_cols": min(frozen_cols, MAX_COLS),
            }
        )

    with transaction.atomic():
        workbook = Workbook.create(
            organisation,
            name=_free_name(organisation, stem[:180] or "Imported sheet"),
            created_by=user,
            first_tab=tabs[0]["name"],
        )
        for index, spec in enumerate(tabs):
            sheet = (
                workbook.live_sheets().first()
                if index == 0
                else Worksheet.add(workbook, spec["name"], created_by=user)
            )
            assert sheet is not None  # noqa: S101 — Workbook.create made the first tab
            sheet.col_widths = spec["col_widths"]
            sheet.merges = spec["merges"]
            sheet.frozen_rows = spec["frozen_rows"]
            sheet.frozen_cols = spec["frozen_cols"]
            sheet.save()
            data_row = CellData.objects.get(worksheet=sheet)
            data_row.cells = spec["cells"]
            data_row.updated_by = user
            data_row.save()
        refresh_values(workbook)
    return ImportResult(workbook, result_unsupported, truncated)


__all__ = ["ImportResult", "import_xlsx", "number_format"]
