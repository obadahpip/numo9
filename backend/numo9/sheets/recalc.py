"""Authoritative values of a workbook (L-01-T04, ADR-0013): the server engine on every live tab."""

from __future__ import annotations

from typing import Any

from .formula import recalculate
from .formula.values import to_json
from .models import CellData, Workbook


def workbook_cells(workbook: Workbook) -> dict[str, dict[str, Any]]:
    """Tab name → cells of every live tab, in tab order."""
    sheets = list(workbook.live_sheets())
    data = {d.worksheet_id: d.cells for d in CellData.objects.filter(worksheet__in=sheets)}
    return {sheet.name: data.get(sheet.pk, {}) for sheet in sheets}


def formula_values(
    workbook: Workbook, cells: dict[str, dict[str, Any]] | None = None
) -> dict[str, dict[str, Any]]:
    """Tab name → {address: JSON value} of every formula cell (``v`` as stored)."""
    sheets = cells if cells is not None else workbook_cells(workbook)
    found: dict[str, dict[str, Any]] = {name: {} for name in sheets}
    for (tab, where), value in recalculate(sheets).items():
        found[tab][where] = to_json(value)
    return found
