"""T-01-T13 — Pydantic row schemas per export type: valid rows parse (Decimal amounts as text,
ISO dates, Xero's words normalised), invalid rows give field-level messages, report summary
rows and voided documents are skipped; every fixture row parses."""

from __future__ import annotations

import pytest

from numo9.xero_import.dialect import inspect
from numo9.xero_import.schemas import SCHEMAS, parse_row
from numo9.xero_import.signatures import detect_type, sheet_score
from tests.xero_import_helpers import EXPORT_FOLDERS, fixture_files


def _rows(folder: str) -> list[tuple[str, dict[str, str]]]:
    path = fixture_files(folder)[0]
    found = inspect(path.read_bytes(), path.name, score_sheet=sheet_score)
    columns = detect_type(found.headers, found.title_rows).columns
    return [
        (
            "dmy" if folder != "account_transactions" else "text",
            {columns[h]: v for h, v in cells.items() if h in columns},
        )
        for _n, cells in found.records()
    ]


@pytest.mark.parametrize("folder", EXPORT_FOLDERS)
def test_every_fixture_row_parses_or_is_skipped(folder: str) -> None:
    outcomes = [parse_row(folder, values, fmt) for fmt, values in _rows(folder)]
    assert outcomes
    assert [o.messages for o in outcomes if o.status == "rejected"] == []


def test_valid_rows_parse_with_decimals_dates_and_enums() -> None:
    line = parse_row(
        "sales_invoices",
        {
            "contact_name": "Lakeshore Paddle Club",
            "number": "INV-0101",
            "date": "05/07/2026",
            "unit_amount": "289.00",
            "quantity": "4",
            "tax_amount": "150.28",
            "amounts_are": "Tax Exclusive",
            "document_type": "Sales invoice",
            "status": "PAID",
        },
        "dmy",
    )
    assert line.status == "ok"
    assert line.parsed["date"] == "2026-07-05" and line.parsed["unit_amount"] == "289.00"
    assert (line.parsed["amounts_are"], line.parsed["document_type"], line.parsed["status"]) == (
        "exclusive",
        "invoice",
        "paid",
    )
    assert (
        parse_row(
            "bills",
            {
                "contact_name": "A",
                "number": "1",
                "date": "2026-07-05",
                "unit_amount": "1",
                "amounts_are": "No Tax",
            },
        ).parsed["amounts_are"]
        == "no_tax"
    )
    assert (
        parse_row(
            "bills",
            {
                "contact_name": "A",
                "number": "1",
                "date": "2026-07-05",
                "unit_amount": "1",
                "amounts_are": "Inclusive",
            },
        ).parsed["amounts_are"]
        == "inclusive"
    )
    account = parse_row(
        "chart_of_accounts",
        {"code": "1000", "name": "Petty Cash", "type": "Current Asset", "balance": "(994.17)"},
    )
    assert account.parsed == {
        "code": "1000",
        "name": "Petty Cash",
        "type": "current_asset",
        "balance": "-994.17",
    }


def test_invalid_rows_give_field_level_messages() -> None:
    bad = parse_row(
        "manual_journals",
        {"narration": "", "date": "31/02/2026", "account_code": "1000", "amount": "12.345"},
    )
    assert bad.status == "rejected"
    found = {m["field"]: m["code"] for m in bad.messages}
    assert found == {
        "narration": "xero_import.row.missing",
        "date": "xero_import.row.invalid_date",
        "amount": "xero_import.row.invalid_amount",
    }
    assert any(m["message"] == "Narration is required." for m in bad.messages)
    typed = parse_row("chart_of_accounts", {"code": "9", "name": "X", "type": "Spaceship"})
    assert typed.messages[0]["code"] == "xero_import.row.invalid_choice"


def test_summary_and_voided_rows_skipped_zero_warned() -> None:
    assert parse_row("trial_balance", {"account": "Total", "debit": "994.17"}).status == "skipped"
    assert (
        parse_row(
            "account_transactions", {"description": "Closing Balance", "running_balance": "-994.17"}
        ).status
        == "skipped"
    )
    voided = parse_row(
        "sales_invoices",
        {
            "contact_name": "A",
            "number": "INV-0104",
            "date": "13/08/2026",
            "unit_amount": "100",
            "status": "VOIDED",
        },
    )
    assert voided.status == "skipped" and voided.messages[0]["code"] == "xero_import.row.voided"
    zero = parse_row(
        "manual_journals",
        {"narration": "N", "date": "03-06-2026", "account_code": "1000", "amount": "0.00"},
    )
    assert zero.status == "warning"


def test_one_schema_per_type() -> None:
    assert set(SCHEMAS) == {*EXPORT_FOLDERS, "payroll_ytd"}  # + payroll YTD (T-01-T43)
