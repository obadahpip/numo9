"""T-01-T05 — ImportRow: hash-partitioned by batch (16 partitions, RLS on each), (batch,
status) index, a row stored once per (batch, file, row_no) so a chunk written twice adds
nothing, and 100,000 rows insert in under 10 seconds."""

from __future__ import annotations

import datetime as dt
import time

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, connection, transaction

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.xero_import.models import ImportBatch, ImportFile, ImportRow, RowStatus
from numo9.xero_import.partitions import PARTITIONS, TABLE
from numo9.xero_import.rowstore import NewRow, insert_rows

pytestmark = pytest.mark.django_db

ROWS = 100_000
BUDGET_SECONDS = 10.0


@pytest.fixture
def file() -> ImportFile:
    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    with org_context(org):
        batch = ImportBatch.objects.create(organisation=org, conversion_date=dt.date(2026, 7, 1))
        made: ImportFile = ImportFile.objects.create(
            organisation=org,
            batch=batch,
            name="sales.csv",
            file_key="k",
            size=1,
            sha256="c" * 64,
        )
    return made


def test_partitioned_by_batch_with_rls_and_status_index() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relkind, relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = %s",
            [TABLE],
        )
        assert cursor.fetchone() == ("p", True, True)
        cursor.execute("SELECT pg_get_partkeydef(%s::regclass)", [TABLE])
        assert cursor.fetchone()[0] == "HASH (batch_id)"
        cursor.execute(
            "SELECT count(*), bool_and(c.relforcerowsecurity) FROM pg_inherits i "
            "JOIN pg_class c ON c.oid = i.inhrelid WHERE i.inhparent = %s::regclass",
            [TABLE],
        )
        assert cursor.fetchone() == (PARTITIONS, True)
        cursor.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname = %s", ["xero_row_batch_status_idx"]
        )
        assert "(batch_id, status)" in cursor.fetchone()[0]


def test_row_fields_target_and_unique(file: ImportFile) -> None:
    contact_type = ContentType.objects.get(app_label="contacts", model="contact")
    with org_context(file.organisation):
        row = ImportRow.objects.create(
            organisation=file.organisation,
            batch=file.batch,
            file=file,
            row_no=2,
            raw={"*ContactName": "Lakeshore Paddle Club"},
            parsed={"name": "Lakeshore Paddle Club"},
            status=RowStatus.WARNING,
            messages=[{"field": "email", "code": "x", "message": "No email"}],
            target_ct=contact_type,
            target_id="9b1c",
        )
        assert row.id and row.pk == (file.batch_id, row.id)
        got = ImportRow.objects.get(batch=file.batch, file=file, row_no=2)
        assert (got.status, got.target_ct, got.messages[0]["field"]) == (
            "warning",
            contact_type,
            "email",
        )
        with pytest.raises(IntegrityError), transaction.atomic():
            ImportRow.objects.create(
                organisation=file.organisation, batch=file.batch, file=file, row_no=2
            )


def test_a_chunk_written_twice_adds_nothing(file: ImportFile) -> None:
    rows = [NewRow(n, {"A": str(n)}) for n in range(2, 12)]
    with org_context(file.organisation):
        assert insert_rows(file, rows) == 10
        assert insert_rows(file, rows[5:] + [NewRow(12, {"A": "12"})]) == 1
        assert ImportRow.objects.filter(batch=file.batch, file=file).count() == 11


def test_100k_rows_insert_under_10_seconds(file: ImportFile) -> None:
    raw = {
        "*InvoiceNumber": "INV-0101",
        "*Description": "Two-person trail tent",
        "*Quantity": "4",
        "*UnitAmount": "289.00",
        "*AccountCode": "4020",
        "*TaxType": "ON HST 13% on Sales",
    }
    rows = (NewRow(n, raw) for n in range(2, ROWS + 2))
    with org_context(file.organisation):
        started = time.perf_counter()
        inserted = insert_rows(file, rows)
        elapsed = time.perf_counter() - started
        assert inserted == ROWS
        assert ImportRow.objects.filter(batch=file.batch, status="ok").count() == ROWS
    print(f"\n100k ImportRow insert: {elapsed:.2f} s")
    assert elapsed < BUDGET_SECONDS
