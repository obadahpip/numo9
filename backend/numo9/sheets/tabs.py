"""Tab operations that change formulas or the tab order (L-01-T12 / T13).

- ``rename_references(formula, old, new)`` — a formula with every ``old!`` tab prefix (any case,
  quoted or not, never inside "text") written as ``new!`` (quoted when it needs to be);
- ``rename_tab(sheet, name, user)`` — renames the tab and rewrites the formulas of every tab of the
  workbook that name it (each rewritten tab gets a new cell version and a ``CellChange``, so open
  browsers merge them); the workbook's structure version + 1;
- ``move_tab(sheet, position)`` — moves a tab and renumbers the others;
- ``delete_tab(sheet)`` — soft-deletes a tab (formulas naming it show ``#REF!``); the last tab of a
  workbook can't be deleted.
"""

from __future__ import annotations

import re
from typing import Any

from django.db import transaction
from django.db.models import F
from django.utils.translation import gettext_lazy as _

from .models import CellChange, CellData, SheetsError, Workbook, Worksheet
from .recalc import formula_values, workbook_cells

_PREFIX = re.compile(r"(?:'((?:[^']|'')+)'|([A-Za-z_][A-Za-z0-9_.]*))!")
_PLAIN = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*$")


def quote_tab(name: str) -> str:
    """A tab name as a formula writes it: bare when it can be, else quoted."""
    return name if _PLAIN.match(name) else "'" + name.replace("'", "''") + "'"


def rename_references(formula: str, old: str, new: str) -> str:
    out: list[str] = []
    i, n = 0, len(formula)
    wanted = old.lower()
    while i < n:
        ch = formula[i]
        if ch == '"':
            j = i + 1
            while j < n:
                if formula[j] == '"':
                    if j + 1 < n and formula[j + 1] == '"':
                        j += 2
                        continue
                    break
                j += 1
            out.append(formula[i : j + 1])
            i = j + 1
            continue
        match = _PREFIX.match(formula, i)
        previous = formula[i - 1] if i else ""
        if match and not (previous.isalnum() or previous in "_.$"):
            quoted, plain = match.groups()
            name = quoted.replace("''", "'") if quoted is not None else plain
            out.append(f"{quote_tab(new)}!" if name.lower() == wanted else match.group(0))
            i = match.end()
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _bump(workbook: Workbook) -> None:
    Workbook._base_manager.filter(pk=workbook.pk).update(version=F("version") + 1)


def rename_tab(sheet: Worksheet, name: str, user: Any = None) -> Worksheet:
    old = sheet.name
    with transaction.atomic():
        sheet.name = name
        sheet.save()
        if old.lower() == sheet.name.lower() and old == sheet.name:
            return sheet
        workbook = sheet.workbook
        for data in CellData.objects.select_for_update().filter(
            worksheet__workbook=workbook, worksheet__deleted_at__isnull=True
        ):
            changed: list[str] = []
            cells = dict(data.cells)
            for where, cell in cells.items():
                if isinstance(cell, dict) and "f" in cell:
                    rewritten = rename_references(cell["f"], old, sheet.name)
                    if rewritten != cell["f"]:
                        cells[where] = {**cell, "f": rewritten}
                        changed.append(where)
            if changed:
                data.cells = cells
                data.version += 1
                data.updated_by = user
                data.save()
                CellChange(
                    organisation_id=data.organisation_id,
                    worksheet_id=data.worksheet_id,
                    version=data.version,
                    cells=sorted(changed),
                    created_by=user,
                ).save()
        _bump(workbook)
    return sheet


def move_tab(sheet: Worksheet, position: int) -> None:
    with transaction.atomic():
        tabs = [t for t in sheet.workbook.live_sheets() if t.pk != sheet.pk]
        position = max(0, min(position, len(tabs)))
        tabs.insert(position, sheet)
        for index, tab in enumerate(tabs):
            if tab.position != index:
                Worksheet._base_manager.filter(pk=tab.pk).update(position=index)
                tab.position = index
        _bump(sheet.workbook)


def delete_tab(sheet: Worksheet) -> None:
    with transaction.atomic():
        live = sheet.workbook.live_sheets()
        if live.count() <= 1:
            raise SheetsError.on(
                "tab",
                _("A workbook keeps at least one tab."),
                "sheets.sheet.last",
            )
        sheet.soft_delete()
        _bump(sheet.workbook)


def refresh_values(workbook: Workbook) -> None:
    """Store the server values of every formula cell of the workbook (after a structure change)."""
    cells = workbook_cells(workbook)
    store_values(workbook, formula_values(workbook, cells))


def store_values(workbook: Workbook, values: dict[str, dict[str, Any]]) -> None:
    """Store ``values`` (tab name → {address: JSON value}) as the formula cells' ``v``."""
    for data in CellData.objects.filter(
        worksheet__workbook=workbook, worksheet__deleted_at__isnull=True
    ).select_related("worksheet"):
        mine = values.get(data.worksheet.name, {})
        updated = dict(data.cells)
        dirty = False
        for where, value in mine.items():
            cell = updated.get(where)
            if isinstance(cell, dict) and "f" in cell and cell.get("v") != value:
                updated[where] = {**cell, "v": value}
                dirty = True
        if dirty:
            CellData.objects.filter(pk=data.pk).update(cells=updated)
