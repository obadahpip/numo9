"""T-01-T10 — export-type detector: every fixture is detected as its export type (the 11 Xero
exports and the tax rates list); look-alike exports are told apart by the title or the Type
column; unknown headers → ``unknown`` with a suggestion list."""

from __future__ import annotations

from pathlib import Path

import pytest

from numo9.xero_import.dialect import inspect
from numo9.xero_import.signatures import (
    SIGNATURES,
    Detection,
    detect_type,
    header_form,
    sheet_score,
)
from tests.xero_import_helpers import EXPORT_FOLDERS, fixture_files


def _detect(path: Path) -> Detection:
    found = inspect(path.read_bytes(), path.name, score_sheet=sheet_score)
    sample = [cells for _number, cells in found.records()[:50]]
    return detect_type(found.headers, found.title_rows, sample)


@pytest.mark.parametrize("folder", EXPORT_FOLDERS)
def test_each_fixture_detected(folder: str) -> None:
    for path in fixture_files(folder):
        if "renamed" in path.name:
            continue
        detection = _detect(path)
        assert detection.export_type == folder, (path.name, detection)
        assert detection.missing == ()
        assert detection.score >= 0.75


def test_twelve_signatures() -> None:
    # The 11 Xero exports and the tax rates list, plus the client's payroll YTD (T-01-T43).
    assert len(SIGNATURES) == 13
    assert {s.export_type for s in SIGNATURES} == {*EXPORT_FOLDERS, "payroll_ytd"}


def test_twins_settled_by_title_or_values() -> None:
    headers = ["Date", "Transaction", "Reference", "Due Date", "Current", "Older", "Total"]
    assert detect_type(headers, ["Aged Payables Detail"]).export_type == "aged_payables"
    assert detect_type(headers, ["Aged Receivables Detail"]).export_type == "aged_receivables"
    by_value = detect_type(headers, [], [{"Transaction": "Bill TS-1"}, {"Transaction": "Bill 2"}])
    assert by_value.export_type == "aged_payables"
    documents = ["*ContactName", "*InvoiceNumber", "*InvoiceDate", "*UnitAmount", "Type"]
    bills = detect_type(documents, [], [{"Type": "Bill"}, {"Type": "Supplier credit note"}])
    sales = detect_type(documents, [], [{"Type": "Sales invoice"}])
    assert (bills.export_type, sales.export_type) == ("bills", "sales_invoices")


def test_unknown_headers_get_suggestions() -> None:
    detection = detect_type(["Date", "Narrative", "Debit", "Credit", "Account Code"])
    assert detection.export_type == "unknown" and detection.columns == {}
    types = [c.export_type for c in detection.suggestions]
    assert types and "account_transactions" in types
    renamed = [p for p in fixture_files("chart_of_accounts") if "renamed" in p.name][0]
    assert _detect(renamed).export_type == "unknown"
    assert "chart_of_accounts" in [c.export_type for c in _detect(renamed).suggestions]


def test_header_form() -> None:
    assert header_form("*AccountCode") == header_form("Account Code") == "accountcode"
    assert header_form("< 1 Month") != header_form("1 Month")
    exact = _detect(fixture_files("aged_receivables")[0]).columns
    assert exact["< 1 Month"] == "under_1_month" and exact["1 Month"] == "month_1"


@pytest.mark.django_db
def test_upload_records_the_detected_type(s3: str, clamd: object) -> None:
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.test import Client

    from numo9.tenancy.models import Organisation
    from tests.journal_helpers import people
    from tests.xero_import_helpers import fixture_bytes

    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/imports/xero/batches"
    batch = client.post(base, {"conversion_date": "2026-07-01"}, content_type="application/json")
    url = f"{base}/{batch.json()['id']}/files"
    files = {
        "ap.xlsx": fixture_bytes("aged_payables", "sample_aged_payables.xlsx"),
        "journals.csv": fixture_bytes("manual_journals", "refined_manual_journals.csv"),
        "odd.csv": b"Date,Narrative,Debit,Credit,Account Code\r\n2026-06-03,x,1,,1000\r\n",
    }
    found = {}
    for name, data in files.items():
        answer = client.post(url, {"file": SimpleUploadedFile(name, data)})
        assert answer.status_code == 201, answer.content
        body = answer.json()["files"][0]
        found[name] = (body["export_type"], body["check"]["detection"])
    assert found["ap.xlsx"][0] == "aged_payables"
    assert found["journals.csv"][0] == "manual_journals"
    assert found["journals.csv"][1]["columns"]["*Narration"] == "narration"
    assert found["odd.csv"][0] == "unknown" and found["odd.csv"][1]["suggestions"]
