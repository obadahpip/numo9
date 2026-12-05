"""N-12-T01 — the Numo9 payroll edition template: sheets, JSON schema, XLSX template download.

Acceptance: the template is documented in docs/payroll/edition-template.md; the committed JSON
schema matches the template definition; the blank XLSX has one worksheet per sheet with its
header row.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

from django.core.management import call_command
from openpyxl import load_workbook

from numo9.payroll.edition_template import (
    METADATA_KEYS,
    SCHEMA_PATH,
    SHEETS,
    STATUTORY_CODES,
    build_template_workbook,
    csv_columns,
    json_schema,
    schema_text,
)
from numo9.payroll.jurisdictions import ALL_JURISDICTIONS, PROVINCES

DOC = Path(__file__).resolve().parents[2] / "docs" / "payroll" / "edition-template.md"


def test_the_committed_schema_matches_the_template_definition() -> None:
    assert SCHEMA_PATH.read_text(encoding="utf-8") == schema_text()
    call_command("payroll_edition_template", "--check", stdout=io.StringIO())


def test_schema_lists_every_sheet_with_its_required_columns() -> None:
    schema = json_schema()
    assert set(schema["properties"]) == {"template_version"} | {s.name for s in SHEETS}
    federal = schema["properties"]["federal"]["items"]
    assert federal["required"] == ["lower", "rate", "constant"]
    assert federal["additionalProperties"] is False
    metadata = schema["properties"]["metadata"]
    assert set(metadata["required"]) == {k for k, (_kind, req, _d) in METADATA_KEYS.items() if req}
    plan = schema["properties"]["statutory"]["items"]["properties"]["plan"]
    assert plan["enum"] == list(STATUTORY_CODES)
    json.dumps(schema)  # serialisable


def test_thirteen_provinces_and_territories_plus_federal() -> None:
    assert len(PROVINCES) == 13
    assert ALL_JURISDICTIONS[0] == "FED"
    assert "QC" in PROVINCES


def test_blank_xlsx_has_a_worksheet_per_sheet_with_headers(tmp_path: Path) -> None:
    book = load_workbook(io.BytesIO(build_template_workbook()))
    assert book.sheetnames == ["readme", *(s.name for s in SHEETS)]
    for sheet in SHEETS:
        header = [c.value for c in book[sheet.name][1]]
        assert tuple(header) == sheet.column_names
    keys = [row[0].value for row in book["metadata"].iter_rows(min_row=2)]
    assert keys == list(METADATA_KEYS)
    target = tmp_path / "template.xlsx"
    call_command("payroll_edition_template", "--xlsx", str(target), stdout=io.StringIO())
    assert target.read_bytes()[:2] == b"PK"


def test_csv_columns_start_with_sheet_and_hold_every_column_once() -> None:
    columns = csv_columns()
    assert columns[0] == "sheet"
    assert len(columns) == len(set(columns))
    for sheet in SHEETS:
        assert set(sheet.column_names) <= set(columns)


def test_template_is_documented() -> None:
    text = DOC.read_text(encoding="utf-8")
    for sheet in SHEETS:
        assert f"`{sheet.name}`" in text
    assert "as confirmed by client/CRA T4127" in text
