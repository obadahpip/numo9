"""L-04-T03 — XLSX export with formulas; ledger functions → value + a note with the formula.

Acceptance: Excel opens the file without repair — checked here as a valid Office Open XML package:
openpyxl loads it, every XML part parses, the content types cover every part, the workbook asks
for a full calculation on load. Also: formulas stay formulas, ledger formulas become the value
computed for the person exporting with the formula in a comment (#NOACCESS as text), formats,
comments, merges, widths and freeze panes are written, the API downloads it.
"""

from __future__ import annotations

import datetime as dt
import io
import zipfile
from typing import Any

import openpyxl
import pytest
from defusedxml import ElementTree  # type: ignore[import-untyped, unused-ignore]
from django.test import Client

from numo9.sheets.ledger_functions import ledger_scope
from numo9.sheets.models import CellData, Worksheet
from numo9.sheets.xlsx_io import export_xlsx
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.sheet_helpers import first_sheet, workbook
from tests.sheet_ledger_helpers import build_ledger, person_with

pytestmark = pytest.mark.django_db

CELLS: dict[str, Any] = {
    "A1": "Account",
    "B1": {"v": "Balance", "c": {"text": "Per the TB", "by": "Dana Lee"}},
    "A2": "Rent",
    "B2": {"f": '=GL("5000","2026-01-01","2026-12-31")', "z": "currency"},
    "B3": {"f": "=B2*2", "z": "number"},
    "C2": {"v": 46387.0, "z": "date"},
    "D2": {"v": 0.13, "z": "percent"},
    "E2": True,
    "F2": {"f": '=IFERROR(1/0,"none")'},
}


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    who = people(org)
    with org_context(org):
        build_ledger(org)
    book = workbook(org, "Lead schedule — Dec 2026")
    sheet = first_sheet(book)
    with org_context(org):
        CellData.objects.filter(worksheet=sheet).update(cells=CELLS)
        Worksheet.objects.filter(pk=sheet.pk).update(
            merges=["A5:C5"], col_widths={"A": 215}, frozen_rows=1, frozen_cols=1
        )
    return {"org": org, "book": book, **who}


def package_is_valid(data: bytes) -> None:
    """What Excel checks before offering a repair: a ZIP of well-formed parts, each with a type."""
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        names = package.namelist()
        assert "[Content_Types].xml" in names and "xl/workbook.xml" in names
        types = ElementTree.fromstring(package.read("[Content_Types].xml"))
        overrides = {e.get("PartName", "").lstrip("/") for e in types if e.get("PartName")}
        defaults = {e.get("Extension") for e in types if e.get("Extension")}
        for name in names:
            if name.endswith((".xml", ".rels", ".vml")):
                ElementTree.fromstring(package.read(name))  # well-formed
            if not name.endswith("/"):
                assert name in overrides or name.rsplit(".", 1)[-1] in defaults, name
        workbook_xml = package.read("xl/workbook.xml").decode()
        assert 'fullCalcOnLoad="1"' in workbook_xml


def test_export_keeps_formulas_and_writes_ledger_values_with_a_note(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]), ledger_scope(ctx["org"], ctx["owner"]):
        data, name = export_xlsx(ctx["book"])
    assert name == "Lead schedule - Dec 2026.xlsx"  # ASCII in the header
    package_is_valid(data)
    ws = openpyxl.load_workbook(io.BytesIO(data))["Sheet1"]
    assert ws["B2"].value == 2400
    assert ws["B2"].comment.text == (
        'Numo9 ledger formula (value as exported): =GL("5000","2026-01-01","2026-12-31")'
    )
    assert ws["B2"].number_format == '"$"#,##0.00'
    assert ws["B3"].value == "=B2*2" and ws["B3"].number_format == "#,##0.00"
    assert ws["F2"].value == '=IFERROR(1/0,"none")'
    assert (ws["C2"].value, ws["C2"].number_format) == (dt.datetime(2026, 12, 31), "yyyy-mm-dd")
    assert ws["D2"].number_format == "0.00%" and ws["E2"].value is True
    assert ws["B1"].comment.text == "Per the TB" and ws["B1"].comment.author == "Dana Lee"
    assert [str(r) for r in ws.merged_cells.ranges] == ["A5:C5"]
    assert ws.column_dimensions["A"].width == 30
    assert ws.freeze_panes == "B2"


def test_a_restricted_person_exports_noaccess_as_text(ctx: dict[str, Any]) -> None:
    reader = person_with(ctx["org"], ["accounting.sheets.view"])
    with org_context(ctx["org"]), ledger_scope(ctx["org"], reader):
        data, _ = export_xlsx(ctx["book"])
    ws = openpyxl.load_workbook(io.BytesIO(data))["Sheet1"]
    assert ws["B2"].value == "#NOACCESS"


def test_the_export_api_downloads_the_file(ctx: dict[str, Any]) -> None:
    client = Client()
    client.force_login(ctx["owner"])
    response = client.get(f"/api/v1/o/{ctx['org'].public_id}/sheets/{ctx['book'].public_id}/export")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/vnd.openxmlformats")
    assert 'filename="Lead schedule - Dec 2026.xlsx"' in response["Content-Disposition"]
    package_is_valid(response.content)
    ws = openpyxl.load_workbook(io.BytesIO(response.content)).active
    assert ws["B2"].value == 2400
