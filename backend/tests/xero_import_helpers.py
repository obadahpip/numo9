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
