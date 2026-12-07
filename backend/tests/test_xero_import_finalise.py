"""T-01-T49 — finalise: preconditions (difference 0.00, 0 rejects, all decisions made, GIFI
unmapped 0 or decided) refused with the exact reason; typed confirmation; per-module lock dates
at the conversion date (A-05) in settings and audit; status finalised; owners notified."""

from __future__ import annotations

import datetime as dt

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.notifications.models import Notification
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from numo9.xero_import.dryrun import run_dry_run
from numo9.xero_import.importer import run_import
from numo9.xero_import.models import ImportBatch, ImportRow, MappingDecision
from tests.xero_dataset import sample
from tests.xero_import_helpers import OWNERS, decided_batch, import_org

pytestmark = pytest.mark.django_db


def imported(name: str) -> ImportBatch:
    org = import_org(name)
    batch: ImportBatch = decided_batch(org, sample().files())
    with org_context(org):
        assert run_dry_run(batch, user=OWNERS[org.pk])["can_import"]
        batch.refresh_from_db()
        run_import(batch, user=OWNERS[org.pk])
    batch.refresh_from_db()
    return batch


def test_refused_with_the_exact_reason_then_finalised_with_locks(sent: list[object]) -> None:
    batch = imported("Finalise Me Ltd")
    org = batch.organisation
    client = Client()
    client.force_login(OWNERS[org.pk])
    url = f"/api/v1/o/{org.public_id}/imports/xero/batches/{batch.public_id}/finalise"
    # A difference with Xero: refused naming it.
    with org_context(org):
        row = ImportRow.objects.filter(batch=batch, file__name="tb_2026-08-31.csv").first()
        assert row is not None
        good = dict(row.parsed)
        row.parsed = {**row.parsed, "debit": "1.00", "credit": ""}
        row.save(update_fields=["parsed"])
    checklist = client.get(url).json()
    assert checklist["ready"] is False
    assert {i["code"]: i["ok"] for i in checklist["items"]}[
        "xero_import.finalise.difference"
    ] is False
    refused = client.post(url, {"confirm": org.name}, content_type="application/json")
    assert refused.status_code == 409
    assert refused.json()["code"] == "xero_import.finalise.difference"
    assert "it must be 0.00" in refused.json()["detail"]
    with org_context(org):
        row.parsed = good
        row.save(update_fields=["parsed"])
        # A pending decision: refused naming it.
        decision = MappingDecision.objects.filter(batch=batch).first()
        assert decision is not None
        MappingDecision.objects.filter(pk=decision.pk).update(decision="pending")
    pending = client.post(url, {"confirm": org.name}, content_type="application/json").json()
    assert pending["code"] == "xero_import.finalise.decisions"
    with org_context(org):
        MappingDecision.objects.filter(pk=decision.pk).update(decision="accepted")
    typo = client.post(url, {"confirm": "finalise"}, content_type="application/json").json()
    assert typo["code"] == "xero_import.finalise.confirmation"
    done = client.post(url, {"confirm": f"  {org.name.upper()} "}, content_type="application/json")
    assert done.status_code == 200, done.content
    assert set(done.json()["locks"]) == {"gl", "ar", "ap", "bank", "payroll", "tax"}
    with org_context(org):
        batch.refresh_from_db()
        assert batch.status == "finalised"
        locks = {lock.module: lock.date for lock in LockDate.objects.filter(level="advisers_only")}
        assert set(locks.values()) == {dt.date(2026, 6, 30)}
        assert AuditEvent.objects.filter(action__startswith="orgsettings.lockdate.").count() >= 6
        assert AuditEvent.objects.filter(action="xero_import.batch.finalised").exists()
        note = Notification.objects.get(title_key="notifications.xero_import.finalised")
        assert note.recipient == OWNERS[org.pk]
    again = client.post(url, {"confirm": org.name}, content_type="application/json").json()
    assert again["code"] == "xero_import.finalise.already"
    undo = f"/api/v1/o/{org.public_id}/imports/xero/batches/{batch.public_id}/undo"
    assert client.post(undo, {}, content_type="application/json").status_code == 409
