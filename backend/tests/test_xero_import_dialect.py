"""T-01-T09 — encoding & dialect detector: UTF-8 with BOM, Windows-1252 and XLSX copies preview
correctly; delimiters sniffed; report title rows skipped to the real header; the XLSX sheet
picked; the first 20 rows previewed; the upload answers with the check."""

from __future__ import annotations

import io
from typing import Any

import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.imports.parser import ImportFileError
from numo9.tenancy.models import Organisation
from numo9.xero_import.dialect import PREVIEW_ROWS, inspect
from tests.journal_helpers import people
from tests.xero_import_helpers import fixture_bytes

COA = ("chart_of_accounts", "refined_chart_of_accounts.csv")


@pytest.mark.parametrize(
    ("folder", "name", "encoding", "bom", "fmt"),
    [
        ("chart_of_accounts", "refined_chart_of_accounts.csv", "utf-8", False, "csv"),
        ("chart_of_accounts", "refined_chart_of_accounts_utf8bom.csv", "utf-8-sig", True, "csv"),
        ("chart_of_accounts", "refined_chart_of_accounts.xlsx", "", False, "xlsx"),
    ],
)
def test_bom_and_xlsx_copies_preview_the_same(
    folder: str, name: str, encoding: str, bom: bool, fmt: str
) -> None:
    found = inspect(fixture_bytes(folder, name), name)
    assert (found.encoding, found.bom, found.format) == (encoding, bom, fmt)
    assert found.headers[:4] == ("*Code", "*Name", "*Type", "*Tax Code")
    assert found.header_row == 1 and found.row_count == 142
    preview = found.preview()
    assert len(preview) == PREVIEW_ROWS
    assert preview[0] == {
        "row": 2,
        "cells": {**preview[0]["cells"], "*Code": "1000", "*Name": "Petty Cash"},  # type: ignore[dict-item]
    }
    assert preview[0]["cells"]["Balance"] == "-994.17"  # type: ignore[index]


def test_windows_1252_reads_accents() -> None:
    found = inspect(fixture_bytes("contacts", "sample_contacts_cp1252.csv"), "contacts.csv")
    assert found.encoding == "cp1252" and not found.bom
    cells = found.preview()[1]["cells"]
    assert cells["POAddressLine1"] == "9 Côte des Pins"  # type: ignore[index]


@pytest.mark.parametrize("delimiter", [";", "\t", "|"])
def test_delimiter_sniffed(delimiter: str) -> None:
    text = fixture_bytes(*COA).decode().replace(",", delimiter)
    found = inspect(text.encode(), "coa.csv")
    assert found.delimiter == delimiter and found.headers[0] == "*Code"


def test_report_title_rows_skipped() -> None:
    tb = inspect(fixture_bytes("trial_balance", "refined_trial_balance.xlsx"), "tb.xlsx")
    assert tb.title_rows == ("Trial Balance", "REFINED", "As at 26 October 2026")
    assert tb.header_row == 5
    assert tb.headers == ("Account Code", "Account", "Account Type", "Debit - YTD", "Credit - YTD")
    assert tb.preview()[0]["cells"]["Credit - YTD"] == "994.17"  # type: ignore[index]
    lines = inspect(
        fixture_bytes("account_transactions", "refined_account_transactions.csv"), "at.csv"
    )
    assert lines.header_row == 5 and lines.headers[0] == "Date" and len(lines.headers) == 13


def _workbook(sheets: dict[str, list[list[Any]]]) -> bytes:
    book = openpyxl.Workbook()
    book.remove(book.active)
    for title, rows in sheets.items():
        sheet = book.create_sheet(title)
        for row in rows:
            sheet.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_xlsx_sheet_pick() -> None:
    data = _workbook(
        {
            "Notes": [["Exported from Xero"], ["See the other sheet"]],
            "Accounts": [
                ["*Code", "*Name", "*Type"],
                ["1000", "Petty Cash", "Current Asset"],
                ["1100", "Short-term Investments", "Current Asset"],
            ],
        }
    )
    found = inspect(data, "coa.xlsx")
    assert found.sheets == ("Notes", "Accounts") and found.sheet == "Accounts"
    assert inspect(data, "coa.xlsx", sheet="Notes").sheet == "Notes"
    scored = inspect(
        data, "coa.xlsx", score_sheet=lambda headers: 1.0 if "*Code" in headers else 0.0
    )
    assert scored.sheet == "Accounts"
    with pytest.raises(ImportFileError) as caught:
        inspect(data, "coa.xlsx", sheet="Missing")
    assert caught.value.code == "xero_import.file.sheet_unknown"


@pytest.mark.django_db
def test_upload_answers_with_the_check(s3: str, clamd: Any) -> None:
    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/imports/xero/batches"
    batch = client.post(base, {"conversion_date": "2026-07-01"}, content_type="application/json")
    data = fixture_bytes("trial_balance", "refined_trial_balance.xlsx")
    answer = client.post(
        f"{base}/{batch.json()['id']}/files", {"file": SimpleUploadedFile("tb.xlsx", data)}
    )
    assert answer.status_code == 201, answer.content
    body = answer.json()["files"][0]
    assert (body["header_row"], body["row_count"], body["sheet"]) == (5, 5, "Trial Balance")
    assert body["check"]["title_rows"][0] == "Trial Balance"
    assert len(body["check"]["preview"]) == 5
    broken = client.post(
        f"{base}/{batch.json()['id']}/files", {"file": SimpleUploadedFile("e.csv", b"\r\n \r\n")}
    )
    assert broken.status_code == 201
    assert broken.json()["files"][0]["check"]["error"]["code"] == "imports.file.empty"
