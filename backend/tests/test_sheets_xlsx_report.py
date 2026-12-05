"""L-04-T02 — unsupported-function report: the cells listed, their values kept.

Acceptance: the report lists every formula Numo9 can't run (tab, cell, formula, reason and missing
functions) and the cells keep Excel's value with a comment naming the formula; nothing is dropped
silently. Also: an existing comment is kept next to the note, cells beyond the limits are
reported as truncated, the API returns the report.
"""

from __future__ import annotations

import io

import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from openpyxl.comments import Comment

from numo9.sheets.models import CellData
from numo9.sheets.xlsx_io import import_xlsx, unsupported_reason
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.sheet_xlsx_helpers import cached, clean_scan, working_paper

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple Bakery Inc.")


@pytest.fixture(autouse=True)
def _scanned(monkeypatch: pytest.MonkeyPatch) -> None:
    clean_scan(monkeypatch)


def test_the_report_lists_the_cells_and_their_values_are_kept(org: Organisation) -> None:
    with org_context(org):
        made = import_xlsx(org, working_paper(), "Lead.xlsx")
        cells = CellData.objects.get(worksheet=made.workbook.live_sheets().first()).cells
    assert made.unsupported == [
        {
            "tab": "Lead schedule",
            "cell": "G2",
            "formula": "=INDEX(B2:B3,1)",
            "reason": "functions",
            "functions": ["INDEX"],
        },
        {
            "tab": "Lead schedule",
            "cell": "H2",
            "formula": "=SUM(B:B)",
            "reason": "syntax",
            "functions": [],
        },
    ]
    assert cells["G2"]["v"] == 1234.5 and "f" not in cells["G2"]
    assert cells["G2"]["c"]["text"] == (
        "Imported from Excel: =INDEX(B2:B3,1) isn't supported, its value is kept."
    )
    assert cells["H2"]["v"] == 3234.5
    assert made.truncated == []


def test_a_comment_and_the_limits(org: Organisation) -> None:
    book = openpyxl.Workbook()
    ws = book.active
    ws.title = "Data"
    ws["A1"] = "=VLOOKUP(1,B1:C2,2,FALSE)+SUMIFS(B1:B2,C1:C2,1)+TODAY()"
    ws["A1"].comment = Comment("Ask the client", "Dana Lee")
    ws["A2"] = "=XLOOKUP(1,B1:B2,C1:C2)"  # supported
    ws["GS1"] = 1  # column 201: beyond the sheet
    ws["A10001"] = 2  # row 10,001
    out = io.BytesIO()
    book.save(out)
    data = cached(out.getvalue(), {"xl/worksheets/sheet1.xml": {"A1": 42}})
    with org_context(org):
        made = import_xlsx(org, data, "Data.xlsx")
        cells = CellData.objects.get(worksheet=made.workbook.live_sheets().first()).cells
    assert [(u["cell"], u["functions"]) for u in made.unsupported] == [("A1", ["SUMIFS", "TODAY"])]
    assert cells["A1"]["c"]["text"].startswith("Ask the client\nImported from Excel: =VLOOKUP")
    assert cells["A1"]["c"]["by"] == "Dana Lee"
    assert cells["A2"]["f"] == "=XLOOKUP(1,B1:B2,C1:C2)"
    assert made.truncated == [
        "Data: 2 cells outside 10,000 rows × 200 columns or past 50,000 cells"
    ]


def test_unsupported_reasons() -> None:
    assert unsupported_reason("=SUM(A1:A3)") is None
    assert unsupported_reason('=GL("5000",1,2)') is None  # ledger functions are Numo9's
    assert unsupported_reason("=NPV(0.1,A1:A3)") == ("functions", ["NPV"])
    assert unsupported_reason("=Sheet1:Sheet3!A1") == ("syntax", [])
    assert unsupported_reason("=" + "1+" * 5000 + "1") == ("too_long", [])


def test_the_api_returns_the_report(org: Organisation) -> None:
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    upload = SimpleUploadedFile("Lead.xlsx", working_paper())
    body = client.post(f"/api/v1/o/{org.public_id}/sheets/import", {"file": upload}).json()
    assert [u["cell"] for u in body["report"]["unsupported"]] == ["G2", "H2"]
    assert body["report"]["truncated"] == []
