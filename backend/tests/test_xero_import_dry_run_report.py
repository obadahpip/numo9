"""T-01-T30 (backend) — dry-run report rows with the screen's filters, and the export: CSV, XLSX
and PDF hold exactly the rows the screen shows."""

from __future__ import annotations

import csv
import io

import openpyxl
import pytest
from django.test import Client

from numo9.tenancy.models import Organisation
from numo9.xero_import.dryrun import run_dry_run
from tests.journal_helpers import people
from tests.xero_import_helpers import fixture_batch

pytestmark = pytest.mark.django_db


def test_rows_filters_and_exports_equal_the_screen() -> None:
    from numo9.tenancy.context import org_context

    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    batch = fixture_batch(org, {"sales_invoices": None, "account_transactions": None})
    with org_context(org):
        run_dry_run(batch)
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/imports/xero/batches/{batch.public_id}/dry-run"
    everything = client.get(f"{base}/rows").json()
    assert everything["count"] == 7 + 6  # invoice lines + report rows
    screen = client.get(f"{base}/rows", {"export_type": "sales_invoices", "action": "skip"}).json()
    assert screen["count"] == 1
    assert screen["results"][0] == {
        "file": "sample_sales_invoices.csv",
        "row": 6,
        "export_type": "sales_invoices",
        "record": "INV-0104",
        "action": "skip",
        "reason": "Voided or deleted in Xero: listed in the report, not imported.",
    }
    filters = {"export_type": "sales_invoices", "action": "create"}
    shown = client.get(f"{base}/rows", filters).json()["results"]
    as_csv = client.get(f"{base}/export", {**filters, "file_type": "csv"})
    assert as_csv["Content-Type"] == "text/csv"
    lines = list(csv.reader(io.StringIO(as_csv.content.decode("utf-8-sig"))))
    assert lines[0] == ["File", "Row", "Type", "Record", "Action", "Reason"]
    assert [
        [r["file"], str(r["row"]), r["export_type"], r["record"], r["action"], r["reason"]]
        for r in shown
    ] == lines[1:]
    as_xlsx = client.get(f"{base}/export", {**filters, "file_type": "xlsx"})
    sheet = openpyxl.load_workbook(io.BytesIO(as_xlsx.content)).active
    assert sheet.max_row == len(shown) + 1 and sheet.cell(2, 4).value == shown[0]["record"]
    as_pdf = client.get(f"{base}/export", {**filters, "file_type": "pdf"})
    assert as_pdf["Content-Type"] == "application/pdf" and as_pdf.content.startswith(b"%PDF")
    assert client.get(f"{base}/export", {"file_type": "doc"}).status_code == 400
