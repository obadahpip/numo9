"""T-01-T44 — import orchestrator: loaders in dependency order, one transaction per loader,
resumable (kill mid-run → resume finishes with the identical result), idempotent (re-run creates
0 and updates 0), audit source=xero_import with file + row on every record."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.contacts.models import Contact
from numo9.ledger.models import JournalEntry, JournalLine
from numo9.purchases.models import Bill, BillPayment
from numo9.sales.models import CustomerPayment, Invoice
from numo9.tenancy.context import org_context
from numo9.xero_import.dryrun import run_dry_run
from numo9.xero_import.importer import ImportInterrupted, ImportRefused, run_import
from numo9.xero_import.models import ImportBatch, ImportRow
from tests.xero_dataset import sample
from tests.xero_import_helpers import OWNERS, decided_batch, import_org

pytestmark = pytest.mark.django_db


def prepared(name: str) -> ImportBatch:
    org = import_org(name)
    batch: ImportBatch = decided_batch(org, sample().files())
    with org_context(org):
        report = run_dry_run(batch, user=OWNERS[org.pk])
    assert report["can_import"], [r for t in report["by_type"] for r in t["rejects"]]
    batch.refresh_from_db()
    return batch


def snapshot(batch: ImportBatch) -> dict[str, Any]:
    with org_context(batch.organisation):
        tb: dict[str, Decimal] = {}
        for line in JournalLine.objects.filter(entry__status="posted").select_related("account"):
            tb[line.account.code] = tb.get(line.account.code, Decimal(0)) + line.debit - line.credit
        return {
            "contacts": Contact.objects.count(),
            "invoices": Invoice.objects.count(),
            "bills": Bill.objects.count(),
            "receipts": CustomerPayment.objects.count(),
            "bill_payments": BillPayment.objects.count(),
            "entries": JournalEntry.objects.filter(status="posted").count(),
            "tb": {k: v for k, v in tb.items() if v},
        }


def test_import_resumes_after_a_lost_worker_with_the_identical_result() -> None:
    whole = prepared("Whole Run Ltd")
    with org_context(whole.organisation):
        done = run_import(whole, user=OWNERS[whole.organisation_id])
    assert done["counts"]["reject"] == 0
    whole.refresh_from_db()
    assert whole.status == "imported"
    chaos = prepared("Chaos Run Ltd")
    with org_context(chaos.organisation), pytest.raises(ImportInterrupted):
        run_import(chaos, user=OWNERS[chaos.organisation_id], stop_after="sales_invoices")
    chaos.refresh_from_db()
    assert chaos.status == "importing" and "sales_invoices" in chaos.stats["import"]["done"]
    with org_context(chaos.organisation):
        assert Invoice.objects.filter(is_opening=False).count() == 2  # committed before the kill
        resumed = run_import(chaos, user=OWNERS[chaos.organisation_id])
    assert resumed["counts"]["reject"] == 0
    assert snapshot(chaos) == snapshot(whole)
    with org_context(whole.organisation):  # idempotent: a re-run changes nothing
        again = run_import(whole, user=OWNERS[whole.organisation_id])
    assert (again["counts"]["create"], again["counts"]["update"]) == (0, 0)
    assert snapshot(whole)["entries"] == snapshot(chaos)["entries"]


def test_every_record_is_attributed_to_its_source_file_and_row() -> None:
    batch = prepared("Audit Trail Ltd")
    with org_context(batch.organisation):
        run_import(batch, user=OWNERS[batch.organisation_id])
        events = AuditEvent.objects.filter(
            organisation=batch.organisation, meta__import_source="xero_import"
        )
        assert events.exists()
        created = events.filter(action__endswith=".created")
        assert created.exists()
        for event in created.filter(object_type__in=["contacts.Contact", "sales.Invoice"]):
            assert event.meta.get("import_file") and event.meta.get("import_row"), event.meta
        summaries = AuditEvent.objects.filter(
            action="audit.batch", object_label__startswith="Xero import"
        )
        assert summaries.count() >= 10
        usable = ImportRow.objects.filter(batch=batch, status__in=["ok", "warning"])
        linked = usable.exclude(target_id="")
        assert (
            linked.filter(file__export_type="sales_invoices").count()
            == usable.filter(file__export_type="sales_invoices").count()
        )


def test_refused_without_a_clean_dry_run_and_the_api(sent: list[Any]) -> None:
    from numo9.notifications.models import Notification
    from numo9.xero_import.tasks import import_job

    org = import_org("Refusals Ltd")
    batch = decided_batch(org, sample().files(month_end_tbs=False))
    with org_context(org), pytest.raises(ImportRefused) as refused:
        run_import(batch)
    assert refused.value.code == "xero_import.import.dry_run_required"
    client = Client()
    client.force_login(OWNERS[org.pk])
    url = f"/api/v1/o/{org.public_id}/imports/xero/batches/{batch.public_id}/import"
    assert client.get(url).status_code == 404
    assert client.post(url).status_code == 409
    with org_context(org):
        run_dry_run(batch, user=OWNERS[org.pk])
    started = client.post(url)
    assert started.status_code == 202, started.content
    message = next(m for m in sent if m["task"] == "numo9.xero_import.import")
    import_job.apply(kwargs=message["kwargs"], task_id=message["task_id"]).get()  # the worker
    shown = client.get(url)
    assert shown.status_code == 200, shown.content
    state = shown.json()
    assert state["status"] == "imported" and state["counts"]["reject"] == 0
    with org_context(org):
        note = Notification.objects.get(recipient=OWNERS[org.pk])
        assert note.title_key == "notifications.xero_import.imported"
