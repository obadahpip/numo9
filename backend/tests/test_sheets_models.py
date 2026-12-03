"""L-01-T03 — Workbook, Worksheet and CellData (sparse JSON per sheet, version int).

Acceptance: a 200 × 50 sheet is stored in < 200 KB (the row's size in PostgreSQL, compressed
TOAST included). Also: a workbook starts with one empty tab; names unique with case ignored among
live rows; period order; tags cleaned; Excel's tab-name rules; the stored cell form is validated;
tenant scoping and row-level security; workbook changes are audited.
"""

from __future__ import annotations

import datetime as dt
import json

import pytest
from django.core.exceptions import ValidationError
from django.db import connection

from numo9.audit.models import AuditEvent
from numo9.sheets.cells import (
    MAX_COLS,
    MAX_ROWS,
    column_letters,
    column_number,
    parse_address,
    validate_cells,
)
from numo9.sheets.models import CellData, SheetsError, Workbook, Worksheet
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import ordinary_role, raw_count, rls_flags
from tests.sheet_helpers import big_sheet, first_sheet, workbook

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def test_a_200_by_50_sheet_is_stored_in_less_than_200_kb(org: Organisation) -> None:
    book = workbook(org)
    sheet = first_sheet(book)
    cells = big_sheet(200, 50)
    assert len(cells) == 200 * 50
    with org_context(org):
        data = sheet.data
        data.cells = cells
        data.version += 1
        data.save()
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_column_size(c.*), pg_column_size(c.cells), octet_length(c.cells::text)"
                " FROM sheets_celldata c WHERE c.id = %s",
                [data.pk],
            )
            row_size, column_size, text_size = cursor.fetchone()
        reloaded = CellData.objects.get(pk=data.pk)
    assert reloaded.cells == cells and reloaded.version == 1
    # The stored row (JSONB, TOAST-compressed) stays far under 200 KB; the plain JSON text is
    # what the API sends (gzip on the wire).
    assert row_size < 200 * 1024, (row_size, column_size, text_size)
    assert len(json.dumps(cells, separators=(",", ":"))) < 300 * 1024


def test_a_workbook_starts_with_one_empty_tab(org: Organisation) -> None:
    book = workbook(org, period_start=dt.date(2026, 12, 1), period_end=dt.date(2026, 12, 31))
    with org_context(org):
        sheets = list(book.live_sheets())
        assert [s.name for s in sheets] == ["Sheet1"]
        assert sheets[0].data.cells == {} and sheets[0].data.version == 0
        assert (book.version, book.read_only, book.template_origin) == (1, False, "")


def test_names_are_unique_with_case_ignored_among_live_workbooks(org: Organisation) -> None:
    first = workbook(org, "Bank lead")
    with pytest.raises(SheetsError) as refused:
        workbook(org, "BANK LEAD ")
    assert refused.value.error_dict["name"][0].code == "sheets.workbook.name_taken"
    with org_context(org):
        first.soft_delete()
    assert workbook(org, "Bank lead").name == "Bank lead"
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    assert workbook(other, "Bank lead").organisation == other


def test_period_order_and_tags(org: Organisation) -> None:
    with pytest.raises(SheetsError) as refused:
        workbook(org, period_start=dt.date(2026, 12, 31), period_end=dt.date(2026, 12, 1))
    assert refused.value.error_dict["period_end"][0].code == "sheets.workbook.period_order"
    book = workbook(org, tags=[" Year-end ", "year-end", "Bank", ""])
    assert book.tags == ["Year-end", "Bank"]
    with pytest.raises(SheetsError):
        workbook(org, "Too many", tags=[f"t{i}" for i in range(11)])


@pytest.mark.parametrize(
    ("name", "ok"),
    [
        ("Rates", True),
        ("Lead schedule 2026", True),
        ("L'été", True),
        ("x" * 31, True),
        ("x" * 32, False),
        ("A/R", False),
        ("Q1:Q2", False),
        ("[draft]", False),
        ("'quoted", False),
        ("", False),
    ],
)
def test_tab_names_follow_excels_rules(org: Organisation, name: str, ok: bool) -> None:
    book = workbook(org)
    with org_context(org):
        if ok:
            assert Worksheet.add(book, name).name == name
        else:
            with pytest.raises(SheetsError):
                Worksheet.add(book, name)


def test_tab_names_unique_in_the_workbook_and_positions_follow(org: Organisation) -> None:
    book = workbook(org)
    with org_context(org):
        rates = Worksheet.add(book, "Rates")
        assert rates.position == 1
        with pytest.raises(SheetsError) as refused:
            Worksheet.add(book, "RATES")
        assert refused.value.error_dict["name"][0].code == "sheets.sheet.name_taken"
        rates.soft_delete()
        assert Worksheet.add(book, "rates").position == 1


def test_addresses() -> None:
    assert parse_address("A1") == (1, 1)
    assert parse_address("GR10000") == (MAX_ROWS, MAX_COLS)
    assert parse_address("GS1") is None and parse_address("A10001") is None
    assert parse_address("a1") is None and parse_address("A0") is None
    assert column_letters(27) == "AA" and column_number("AA") == 27
    assert column_letters(MAX_COLS) == "GR"


@pytest.mark.parametrize(
    ("cells", "code"),
    [
        ([], "sheets.cells.shape"),
        ({"A0": 1}, "sheets.cell.address"),
        ({"GS1": 1}, "sheets.cell.address"),
        ({"A1": None}, "sheets.cell.value"),
        ({"A1": [1]}, "sheets.cell.value"),
        ({"A1": {"x": 1}}, "sheets.cell.value"),
        ({"A1": {"f": "SUM(A2)"}}, "sheets.cell.formula"),
        ({"A1": {"f": "=" + "1+" * 5000 + "1"}}, "sheets.cell.formula_too_long"),
        ({"A1": "x" * 32_768}, "sheets.cell.text_too_long"),
        ({"A1": {"v": 1, "z": "bitcoin"}}, "sheets.cell.format"),
        ({"A1": {"v": 1, "c": {"text": " "}}}, "sheets.cell.comment"),
    ],
)
def test_the_stored_cell_form_is_validated(cells: object, code: str) -> None:
    with pytest.raises(ValidationError) as refused:
        validate_cells(cells)
    assert refused.value.code == code


def test_valid_cells_pass() -> None:
    validate_cells(
        {
            "A1": "Rent",
            "B1": 1234.5,
            "C1": True,
            "D1": {"f": "=B1*2", "v": 2469},
            "E1": {"f": "=1/0", "v": {"error": "#DIV/0!"}},
            "F1": {"v": 46023, "z": "date"},
            "G1": {"c": {"text": "Ask the client", "by": "S. T.", "at": "2026-12-03T14:02:00Z"}},
            "H1": "x" * 32_767,
        }
    )


def test_tenant_scoping_and_row_level_security(org: Organisation) -> None:
    for table in ("sheets_workbook", "sheets_worksheet", "sheets_celldata"):
        assert rls_flags(table) == (True, True)
    workbook(Organisation.objects.create(name="Northern Lights Ltd."), "Theirs")
    workbook(org, "Ours")
    with org_context(org):
        assert list(Workbook.objects.values_list("name", flat=True)) == ["Ours"]
    with org_context(org), ordinary_role():
        assert raw_count("sheets_workbook") == 1
        assert raw_count("sheets_worksheet") == 1
        assert raw_count("sheets_celldata") == 1


def test_workbook_changes_are_audited(org: Organisation) -> None:
    book = workbook(org)
    with org_context(org):
        book.name = "Lead schedule — Dec 2026 (final)"
        book.save()
        events = AuditEvent.objects.filter(
            object_type="sheets.Workbook", object_id=str(book.public_id)
        )
        assert events.count() >= 2
