"""L-04-T01 — XLSX import (openpyxl) → CellData with formulas, formats and merges.

Acceptance: the fixture workbook imports — tabs, values, dates, booleans, formulas (recalculated
by the server), number formats, comments, merged ranges, column widths and freeze panes; a sheet
name is made a valid, unique tab name. Also: a file that isn't a workbook is
refused, the API creates the sheet.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.sheets.models import CellData
from numo9.sheets.xlsx_io import import_xlsx, number_format, tab_name
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.sheet_xlsx_helpers import clean_scan, working_paper

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple Bakery Inc.")


@pytest.fixture(autouse=True)
def _scanned(monkeypatch: pytest.MonkeyPatch) -> None:
    clean_scan(monkeypatch)


def tabs_of(org: Organisation, book: Any) -> dict[str, Any]:
    with org_context(org):
        sheets = list(book.live_sheets())
        data = {d.worksheet_id: d.cells for d in CellData.objects.filter(worksheet__in=sheets)}
    return {s.name: (s, data[s.pk]) for s in sheets}


def test_the_fixture_workbook_imports(org: Organisation) -> None:
    with org_context(org):
        made = import_xlsx(org, working_paper(), "Lead schedule FY2026.xlsx")
    book = made.workbook
    assert book.name == "Lead schedule FY2026"
    tabs = tabs_of(org, book)
    assert list(tabs) == ["Lead schedule", "Rates 2026"]
    sheet, cells = tabs["Lead schedule"]
    assert cells["A1"] == "Account"
    assert cells["B2"] == {"v": 1234.5, "z": "number"}
    assert cells["B3"] == {"v": 2000.0, "z": "currency"}
    assert cells["B4"] == {"f": "=SUM(B2:B3)", "v": 3234.5, "z": "number"}
    assert cells["C2"] == {"v": 46387.0, "z": "date"}
    assert cells["D2"] == {"v": 0.13, "z": "percent"}
    assert cells["E2"] is True
    assert cells["F2"] == {"f": "='Rates 2026'!A1*B2", "v": 61.725}
    assert cells["B8"] == {"f": '=IF(B4>3000,"Over","Under")', "v": "Over"}
    assert cells["B9"]["v"] == 160.49
    assert cells["A5"]["c"] == {"text": "Checked against the December statement", "by": "Sam Patel"}
    assert sheet.merges == ["A7:C7"]
    assert sheet.col_widths == {"A": 215}
    assert (sheet.frozen_rows, sheet.frozen_cols) == (1, 1)
    # unsupported formulas keep Excel's value (reported by L-04-T02)
    assert cells["G2"]["v"] == 1234.5 and "f" not in cells["G2"]
    assert cells["H2"]["v"] == 3234.5 and "f" not in cells["H2"]
    rates = tabs["Rates 2026"][1]
    assert rates["A2"] == {"f": "=A1*2", "v": 0.1}


def test_tab_names_and_number_formats() -> None:
    taken: set[str] = set()
    assert tab_name("Rates/2026", taken) == "Rates-2026"
    assert tab_name("rates-2026", taken) == "rates-2026 (2)"
    assert tab_name("'Quoted'", taken) == "Quoted"
    assert len(tab_name("x" * 40, taken)) == 31
    assert number_format("General", False) is None
    assert number_format("#,##0.00 [$CAD]", False) == "currency"
    assert number_format("0.0%", False) == "percent"
    assert number_format("@", False) == "text"
    assert number_format("d-mmm-yy", True) == "date"
    assert number_format("0", False) == "number"


def test_a_file_that_isnt_a_workbook_is_refused(org: Organisation) -> None:
    with org_context(org), pytest.raises(ValidationError) as caught:
        import_xlsx(org, b"not a zip", "broken.xlsx")
    assert caught.value.error_dict["file"][0].code == "sheets.import.unreadable"


def test_import_api(org: Organisation) -> None:
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    upload = SimpleUploadedFile("Lead schedule FY2026.xlsx", working_paper())
    response = client.post(f"/api/v1/o/{org.public_id}/sheets/import", {"file": upload})
    assert response.status_code == 201, response.content
    body = response.json()
    assert [t["name"] for t in body["tabs"]] == ["Lead schedule", "Rates 2026"]
    missing = client.post(f"/api/v1/o/{org.public_id}/sheets/import", {})
    assert missing.status_code == 400
