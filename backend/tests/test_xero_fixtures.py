"""T-01-T02: the Xero export fixture tree — one folder per export type, every file readable by
the B-03 parser, the README lists each type's headers."""

from __future__ import annotations

import re

import pytest

from numo9.imports.parser import parse_file
from tests.xero_import_helpers import EXPORT_FOLDERS, FIXTURES, fixture_files


def test_every_export_type_has_a_folder_with_files() -> None:
    assert len(EXPORT_FOLDERS) == 12  # 11 exports + the tax rates list
    for folder in EXPORT_FOLDERS:
        assert fixture_files(folder), folder


def _readme_columns() -> dict[str, list[str]]:
    table: dict[str, list[str]] = {}
    for line in (FIXTURES / "README.md").read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\| `([a-z_]+)/` \|[^|]*\| (.*) \|$", line)
        if match:
            table[match.group(1)] = re.findall(r"`([^`]+)`", match.group(2))
    return table


@pytest.mark.parametrize("folder", EXPORT_FOLDERS)
def test_fixture_loads_and_matches_readme(folder: str) -> None:
    table = _readme_columns()
    columns = table[folder]
    if folder == "bills":  # "as sales invoices without BrandingTheme"
        columns = [c for c in table["sales_invoices"] if c != "BrandingTheme"]
    elif folder == "aged_payables":  # "as aged receivables"
        columns = table["aged_receivables"]
    for path in fixture_files(folder):
        if "renamed" in path.name:
            continue
        parsed = parse_file(path.read_bytes(), path.name)
        sheet = parsed.sheet
        # Reports start with title rows: the column row is the first that carries the columns.
        rows = [sheet.headers, *[row.cells for row in sheet.rows]]
        header = next(row for row in rows if row and row[0] == columns[0])
        assert [cell for cell in header if cell][: len(columns)] == columns, path.name


def test_refined_counts() -> None:
    coa = parse_file(
        (FIXTURES / "chart_of_accounts" / "refined_chart_of_accounts.csv").read_bytes(), "coa.csv"
    ).sheet
    status = coa.headers.index("Status")
    active = [r for r in coa.rows if r.cells[status] == "ACTIVE"]
    assert len(active) == 139 and len(coa.rows) == 142
    rates = parse_file(
        (FIXTURES / "tax_rates" / "refined_tax_rates.csv").read_bytes(), "rates.csv"
    ).sheet
    assert len(rates.rows) == 36


def test_encoding_variants_read_the_same() -> None:
    plain = parse_file((FIXTURES / "contacts" / "sample_contacts.csv").read_bytes(), "a.csv").sheet
    legacy = parse_file(
        (FIXTURES / "contacts" / "sample_contacts_cp1252.csv").read_bytes(), "b.csv"
    )
    assert legacy.encoding == "cp1252"
    assert legacy.sheet.rows == plain.rows
