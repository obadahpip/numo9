"""T-01-T50 — import audit report (gap #37): every record the batch created / updated with its
source file and row and before → after; CSV / XLSX / PDF exports = the screen's rows."""

from __future__ import annotations

import csv
import io

import pytest
from django.test import Client
from openpyxl import load_workbook

from numo9.tenancy.context import org_context
from numo9.xero_import.dryrun import run_dry_run
from numo9.xero_import.importer import run_import
from numo9.xero_import.models import ImportBatch
from tests.xero_dataset import sample
from tests.xero_import_helpers import OWNERS, decided_batch, import_org

pytestmark = pytest.mark.django_db


def test_report_rows_and_exports_equal_the_screen() -> None:
    org = import_org("Audit Report Ltd")
    batch: ImportBatch = decided_batch(org, sample().files(month_end_tbs=False))
    with org_context(org):
        assert run_dry_run(batch, user=OWNERS[org.pk])["can_import"]
        batch.refresh_from_db()
        run_import(batch, user=OWNERS[org.pk])
    client = Client()
    client.force_login(OWNERS[org.pk])
    url = f"/api/v1/o/{org.public_id}/imports/xero/batches/{batch.public_id}/audit"
    shown = client.get(url, {"action": "created", "limit": "2000"}).json()
    rows = shown["results"]
    assert shown["count"] == len(rows) > 20
    contacts = [r for r in rows if r["record_type"] == "contacts.Contact"]
    assert contacts and all(r["file"] == "contacts.csv" and r["row"] for r in contacts)
    assert "display_name: — → Lakeshore Paddle Club" in next(
        r["changes"] for r in contacts if "Lakeshore" in r["record"]
    )
    invoices = client.get(url, {"record_type": "sales.Invoice", "limit": "2000"}).json()["results"]
    assert {r["action"] for r in invoices} >= {"sales.invoice.created", "sales.invoice.updated"}
    assert all(r["file"] for r in invoices if r["action"] == "sales.invoice.created")
    csv_rows = list(
        csv.reader(
            io.StringIO(
                client.get(
                    f"{url}/export", {"file_type": "csv", "action": "created"}
                ).content.decode("utf-8-sig")
            )
        )
    )
    assert len(csv_rows) - 1 == len(rows)
    assert csv_rows[1] == [
        rows[0][k] for k in ("when", "action", "record_type", "record", "file", "row", "changes")
    ]
    xlsx = client.get(f"{url}/export", {"file_type": "xlsx", "action": "created"})
    sheet = load_workbook(io.BytesIO(xlsx.content)).active
    assert sheet.max_row - 1 == len(rows)
    pdf = client.get(f"{url}/export", {"file_type": "pdf", "action": "created"})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
