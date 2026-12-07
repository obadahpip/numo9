"""Helpers of the Xero importer tests (T-01): the fixture tree ``tests/fixtures/xero``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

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


def parsed_fixture(
    folder: str, name: str | None = None, *, everything: bool = False
) -> list[dict[str, Any]]:
    """A fixture's rows as the parser job leaves them: usable rows' parsed values with
    ``_file`` / ``_row`` (what the mappers read), without the database. ``everything`` keeps
    every row with ``_status`` / ``_messages`` (rejected and skipped too)."""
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
    rows: list[dict[str, Any]] = []
    for number, cells in records:
        values = {columns[h]: v for h, v in cells.items() if h in columns}
        outcome = parse_row(folder, values, fmt)
        if everything:
            rows.append(
                {
                    **outcome.parsed,
                    "_file": path.name,
                    "_row": number,
                    "_status": outcome.status,
                    "_messages": outcome.messages,
                }
            )
        elif outcome.status in ("ok", "warning"):
            rows.append({**outcome.parsed, "_file": path.name, "_row": number})
    return rows


def fixture_batch(org: Any, folders: dict[str, str | None], **batch_values: Any) -> Any:
    """A batch of ``org`` whose files are the given fixtures, parsed into ImportRows as the
    parser job would (no object storage): ``{folder: file name or None for the first}``."""
    import datetime as dt
    import hashlib

    from numo9.tenancy.context import org_context
    from numo9.xero_import.models import ImportBatch, ImportFile
    from numo9.xero_import.rowstore import NewRow, insert_rows

    with org_context(org):
        batch = ImportBatch.objects.create(
            organisation=org,
            conversion_date=batch_values.pop("conversion_date", dt.date(2026, 7, 1)),
            **batch_values,
        )
        for folder, name in folders.items():
            path = FIXTURES / folder / name if name else fixture_files(folder)[0]
            file = ImportFile.objects.create(
                organisation=org,
                batch=batch,
                name=path.name,
                export_type=folder,
                file_key=f"fixture/{path.name}",
                size=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                status="parsed",
            )
            rows: list[dict[str, Any]] = parsed_fixture(folder, path.name, everything=True)
            insert_rows(
                file,
                [
                    NewRow(
                        int(r["_row"]),
                        {},
                        {k: v for k, v in r.items() if not k.startswith("_")},
                        str(r["_status"]),
                        list(r["_messages"]),
                    )
                    for r in rows
                ],
            )
    return batch
