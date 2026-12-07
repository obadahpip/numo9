"""Helpers of the Xero importer tests (T-01): the fixture tree ``tests/fixtures/xero``."""

from __future__ import annotations

from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "xero"

#: Folder per export type (T-01-T02) — the 11 Xero exports and the tax rates list.
EXPORT_FOLDERS: tuple[str, ...] = (
    "chart_of_accounts",
    "contacts",
    "items",
    "sales_invoices",
    "bills",
    "manual_journals",
    "account_transactions",
    "fixed_assets",
    "trial_balance",
    "aged_receivables",
    "aged_payables",
    "tax_rates",
)


def fixture_path(folder: str, name: str) -> Path:
    return FIXTURES / folder / name


def fixture_bytes(folder: str, name: str) -> bytes:
    return fixture_path(folder, name).read_bytes()


def fixture_files(folder: str) -> list[Path]:
    return sorted(p for p in (FIXTURES / folder).iterdir() if p.suffix in (".csv", ".xlsx"))


def parsed_fixture(folder: str, name: str | None = None) -> list[dict[str, object]]:
    """A fixture's rows as the parser job leaves them: usable rows' parsed values with
    ``_file`` / ``_row`` (what the mappers read), without the database."""
    from numo9.xero_import.dates import detect_format
    from numo9.xero_import.dialect import inspect
    from numo9.xero_import.inspection import DATE_FIELDS
    from numo9.xero_import.schemas import parse_row
    from numo9.xero_import.signatures import detect_type, sheet_score

    path = FIXTURES / folder / name if name else fixture_files(folder)[0]
    found = inspect(path.read_bytes(), path.name, score_sheet=sheet_score)
    columns = detect_type(found.headers, found.title_rows).columns
    records = found.records()
    dates = [(n, c[h]) for n, c in records for h, k in columns.items() if k in DATE_FIELDS]
    fmt = detect_format(dates).format if dates else "dmy"
    rows: list[dict[str, object]] = []
    for number, cells in records:
        values = {columns[h]: v for h, v in cells.items() if h in columns}
        outcome = parse_row(folder, values, fmt)
        if outcome.status in ("ok", "warning"):
            rows.append({**outcome.parsed, "_file": path.name, "_row": number})
    return rows
