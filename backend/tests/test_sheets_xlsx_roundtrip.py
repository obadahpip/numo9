"""L-04-T04 — round trip: values and formulas preserved (import → export → import).

Acceptance: 100 % of the fixture cells are equal after the round trip — every formula's text and
value, every literal, format and comment, plus merges, column widths and freeze panes — for the
Excel working paper and for a 200 × 50 Numo9 sheet. Ledger formulas come back as their value with
the formula in the comment (by design, L-04-T03).
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.sheets.ledger_functions import ledger_scope
from numo9.sheets.models import CellData, Worksheet
from numo9.sheets.xlsx_io import export_xlsx, import_xlsx
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.sheet_helpers import big_sheet, first_sheet, workbook
from tests.sheet_ledger_helpers import build_ledger
from tests.sheet_xlsx_helpers import working_paper

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple Bakery Inc.")


def snapshot(org: Organisation, book: Any) -> dict[str, Any]:
    with org_context(org):
        sheets = list(book.live_sheets())
        data = {d.worksheet_id: d.cells for d in CellData.objects.filter(worksheet__in=sheets)}
        return {
            s.name: {
                "cells": data[s.pk],
                "merges": s.merges,
                "col_widths": s.col_widths,
                "frozen": (s.frozen_rows, s.frozen_cols),
            }
            for s in sheets
        }


def round_trip(org: Organisation, book: Any, user: Any = None) -> Any:
    with org_context(org), ledger_scope(org, user, system=user is None):
        data, name = export_xlsx(book)
        return import_xlsx(org, data, name, user).workbook


def normalise(cell: Any) -> Any:
    """Numbers compared as floats (Excel has one number type)."""
    if isinstance(cell, bool) or cell is None:
        return cell
    if isinstance(cell, int | float):
        return float(cell)
    if isinstance(cell, dict):
        out = {k: normalise(v) for k, v in cell.items() if k != "c"}
        if "c" in cell:
            out["c"] = {"text": cell["c"]["text"]}
        if set(out) == {"v"}:
            return out["v"]
        return out
    return cell


def assert_same(before: dict[str, Any], after: dict[str, Any]) -> int:
    assert list(before) == list(after)
    compared = 0
    for tab, first in before.items():
        second = after[tab]
        assert (first["merges"], first["col_widths"], first["frozen"]) == (
            second["merges"],
            second["col_widths"],
            second["frozen"],
        ), tab
        assert sorted(first["cells"]) == sorted(second["cells"]), tab
        for where, cell in first["cells"].items():
            assert normalise(cell) == normalise(second["cells"][where]), f"{tab}!{where}"
            compared += 1
    return compared


def test_the_excel_working_paper_survives_a_round_trip(org: Organisation) -> None:
    with org_context(org):
        first = import_xlsx(org, working_paper(), "Lead.xlsx").workbook
    before = snapshot(org, first)
    after = snapshot(org, round_trip(org, first))
    assert assert_same(before, after) == 20  # 100 % of the cells (18 + 2)
    lead = after["Lead schedule"]["cells"]
    assert lead["B4"]["f"] == "=SUM(B2:B3)" and lead["B4"]["v"] == 3234.5
    assert lead["F2"]["f"] == "='Rates 2026'!A1*B2"


def test_a_200_by_50_numo9_sheet_survives_a_round_trip(org: Organisation) -> None:
    book = workbook(org, "Big lead schedule")
    sheet = first_sheet(book)
    cells = big_sheet()
    cells["AZ1"] = {"v": 46387.0, "z": "date"}
    cells["AZ2"] = {"v": 0.135, "z": "percent"}
    cells["AZ3"] = {"v": "00123", "z": "text"}
    cells["AZ4"] = True
    cells["AZ5"] = {"f": '=IF(B2>1000,"big","small")&" "&ROUND(B2,0)'}
    with org_context(org):
        CellData.objects.filter(worksheet=sheet).update(cells=cells)
        Worksheet.objects.filter(pk=sheet.pk).update(
            merges=["AY10:AZ10"], col_widths={"A": 180, "B": 110}, frozen_rows=1, frozen_cols=1
        )
        from numo9.sheets.tabs import refresh_values

        refresh_values(book)
    before = snapshot(org, book)
    after = snapshot(org, round_trip(org, book))
    assert assert_same(before, after) == len(cells) == 200 * 50 + 5


def test_ledger_formulas_come_back_as_values_with_the_formula_noted(org: Organisation) -> None:
    who = people(org)
    with org_context(org):
        build_ledger(org)
    book = workbook(org, "Rent")
    sheet = first_sheet(book)
    with org_context(org):
        CellData.objects.filter(worksheet=sheet).update(
            cells={"B2": {"f": '=GL("5000","2026-01-01","2026-12-31")'}, "B3": {"f": "=B2*2"}}
        )
    after = snapshot(org, round_trip(org, book, who["owner"]))["Sheet1"]["cells"]
    assert after["B2"]["v"] == 2400
    assert after["B2"]["c"]["text"].endswith('=GL("5000","2026-01-01","2026-12-31")')
    assert after["B3"] == {"f": "=B2*2", "v": 4800}
