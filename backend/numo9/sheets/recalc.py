"""Authoritative values of a workbook (L-01-T04, ADR-0013): the server engine on every live tab.

Ledger functions (L-02) read the ledger scope the API opened for the reader (``ledger_functions
.ledger_scope``); an internal recalculation without one uses a system scope."""

from __future__ import annotations

from typing import Any

from . import ledger_functions  # registers the server-only ledger functions (L-02)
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
    with ledger_functions.ensure_scope(workbook.organisation) as scope:
        scope.pending = sheets  # prefetched at the first ledger value not in the cache
        computed = recalculate(sheets)
        scope.pending = None
        scope.flush()
    for (tab, where), value in computed.items():
        found[tab][where] = to_json(value)
    return found
