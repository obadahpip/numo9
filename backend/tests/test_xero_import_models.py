"""T-01-T04 — ImportBatch / ImportFile: created and audited, scoped to the organisation (and
by row-level security), one active batch per organisation, one copy of a file per batch, both
models in the tenant-sweep registry."""

from __future__ import annotations

import datetime as dt

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.audit.models import AuditEvent
from numo9.tenancy.context import TenantContextMissing, org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import SWEEP_FACTORIES
from numo9.xero_import.models import BatchStatus, ExportType, ImportBatch, ImportFile

pytestmark = pytest.mark.django_db
D = dt.date(2026, 7, 1)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Northbay Trail Outfitters")


def _batch(org: Organisation, **values: object) -> ImportBatch:
    with org_context(org):
        batch: ImportBatch = ImportBatch.objects.create(
            organisation=org, conversion_date=D, **values
        )
    return batch


def _file(batch: ImportBatch, sha: str = "a" * 64) -> ImportFile:
    with org_context(batch.organisation):
        file: ImportFile = ImportFile.objects.create(
            organisation=batch.organisation,
            batch=batch,
            name="contacts.csv",
            file_key=f"org/{batch.organisation.public_id}/imports/contacts.csv",
            size=120,
            sha256=sha,
            export_type=ExportType.CONTACTS,
        )
    return file


def test_create_batch_and_file_audited(org: Organisation) -> None:
    batch = _batch(org)
    assert (batch.source, batch.kind, batch.status, batch.stats) == (
        "xero",
        "conversion",
        "draft",
        {},
    )
    file = _file(batch)
    assert file.row_count == 0 and file.export_type == "contacts"
    with org_context(org):
        assert AuditEvent.objects.filter(
            object_type="xero_import.ImportBatch", object_id=str(batch.public_id)
        ).exists()
        assert AuditEvent.objects.filter(
            object_type="xero_import.ImportFile", object_id=str(file.public_id)
        ).exists()


def test_scoped_to_the_organisation(org: Organisation) -> None:
    other = Organisation.objects.create(name="Other Co.")
    mine, theirs = _batch(org), _batch(other)
    _file(theirs)
    with org_context(org):
        assert list(ImportBatch.objects.all()) == [mine]
        assert not ImportFile.objects.exists()
    with pytest.raises(TenantContextMissing):
        ImportBatch.objects.count()


def test_one_active_batch_per_organisation(org: Organisation) -> None:
    first = _batch(org)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        ImportBatch.objects.create(organisation=org, conversion_date=D)
    with org_context(org):
        first.status = BatchStatus.UNDONE
        first.save()
        second = ImportBatch.objects.create(organisation=org, conversion_date=D)
        assert list(ImportBatch.objects.active()) == [second]
        assert not first.is_active and second.is_active


def test_same_file_once_per_batch(org: Organisation) -> None:
    batch = _batch(org)
    _file(batch)
    with pytest.raises(IntegrityError), transaction.atomic():
        _file(batch)
    _file(batch, sha="b" * 64)


def test_in_the_tenant_sweep_registry(org: Organisation) -> None:
    batch = SWEEP_FACTORIES["xero_import.ImportBatch"](org)
    file = SWEEP_FACTORIES["xero_import.ImportFile"](org)
    assert isinstance(batch, ImportBatch) and isinstance(file, ImportFile)
    assert file.batch_id == batch.pk
    assert SWEEP_FACTORIES["xero_import.ImportBatch"](org) == batch


@pytest.mark.parametrize("table", ["xero_import_importbatch", "xero_import_importfile"])
def test_tables_have_row_level_security(table: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = %s", [table]
        )
        assert cursor.fetchone() == (True, True)
