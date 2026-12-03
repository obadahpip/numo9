"""Shared helpers for the sheets tests (L-01)."""

from __future__ import annotations

from typing import Any

from numo9.sheets.cells import address
from numo9.sheets.models import Workbook, Worksheet
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def workbook(
    organisation: Organisation, name: str = "Lead schedule — Dec 2026", **fields: Any
) -> Workbook:
    """A saved workbook with its first tab (runs every save rule)."""
    with org_context(organisation):
        return Workbook.create(organisation, name=name, **fields)


def first_sheet(book: Workbook) -> Worksheet:
    with org_context(book.organisation):
        return book.live_sheets().first()  # type: ignore[return-value]


def big_sheet(rows: int = 200, cols: int = 50) -> dict[str, Any]:
    """A realistic working paper: labels in column A, amounts with cents, a SUM row every 10
    rows (formula + cached value), a few formats and comments."""
    cells: dict[str, Any] = {}
    for row in range(1, rows + 1):
        cells[address(row, 1)] = f"Account {1000 + row} — line {row}"
        for col in range(2, cols + 1):
            where = address(row, col)
            if row % 10 == 0:
                top = address(row - 9, col)
                bottom = address(row - 1, col)
                cells[where] = {"f": f"=SUM({top}:{bottom})", "v": 123456.78, "z": "currency"}
            else:
                cells[where] = round(row * 1000 + col * 13.37 + 0.01 * (row % 7), 2)
        if row % 50 == 0:
            cells[address(row, 2)] = {"v": 42.5, "c": {"text": "Agrees to the TB", "by": "S. T."}}
    return cells
