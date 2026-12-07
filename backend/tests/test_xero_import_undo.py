"""T-01-T48 — undo a batch before finalise: every record the batch made reversed / removed
through the services, ExternalRefs removed, audit entry; the organisation identical to its
pre-import snapshot (live row counts + TB); refused after finalise."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.banking.models import BankTransaction
from numo9.contacts.models import Contact
from numo9.conversion.models import ConversionSession
from numo9.ledger.models import Account, JournalLine
from numo9.purchases.models import Bill, BillPayment
from numo9.sales.models import CreditNote, CustomerPayment, Invoice
from numo9.tenancy.context import org_context
from numo9.xero_import.dryrun import run_dry_run
from numo9.xero_import.importer import run_import
from numo9.xero_import.models import ExternalRef, ImportBatch
from tests.xero_dataset import sample
from tests.xero_import_helpers import OWNERS, decided_batch, import_org

pytestmark = pytest.mark.django_db


def snapshot() -> dict[str, Any]:
    tb: dict[str, Decimal] = {}
    for line in JournalLine.objects.filter(entry__status__in=["posted", "reversed"]).select_related(
        "account"
    ):
        tb[line.account.code] = tb.get(line.account.code, Decimal(0)) + line.debit - line.credit
    live = {"deleted_at__isnull": True}
    return {
        # System accounts (AR, AP, GST/HST…) stay at zero with their reversed history.
        "accounts": Account.objects.filter(status="active", system_role="", **live).count(),
        "contacts": Contact.objects.filter(status="active", **live).count(),
        "invoices": Invoice.objects.filter(**live).exclude(status="void").count(),
        "credit_notes": CreditNote.objects.filter(**live).exclude(status="void").count(),
        "bills": Bill.objects.filter(**live).exclude(status="void").count(),
        "receipts": CustomerPayment.objects.exclude(status="void").count(),
        "bill_payments": BillPayment.objects.exclude(status="void").count(),
        "bank_transactions": BankTransaction.objects.exclude(status="voided").count(),
        "conversions": ConversionSession.objects.filter(**live).count(),
        "tb": {k: v for k, v in tb.items() if v},
    }


def test_undo_restores_the_pre_import_snapshot_and_is_refused_after_finalise() -> None:
    org = import_org("Undo Me Ltd")
    batch: ImportBatch = decided_batch(org, sample().files())
    with org_context(org):
        before = snapshot()
        assert run_dry_run(batch, user=OWNERS[org.pk])["can_import"]
        batch.refresh_from_db()
        run_import(batch, user=OWNERS[org.pk])
        assert snapshot() != before
    client = Client()
    client.force_login(OWNERS[org.pk])
    url = f"/api/v1/o/{org.public_id}/imports/xero/batches/{batch.public_id}/undo"
    done = client.post(url, {"reason": "Wrong conversion date"}, content_type="application/json")
    assert done.status_code == 200, done.content
    counts = done.json()["counts"]
    assert not [k for k in counts if k.endswith("_kept") and not k.endswith("system_kept")], counts
    assert counts["invoices_voided"] == 2 and counts["payments_deleted"] == 2
    with org_context(org):
        assert snapshot() == before
        for account in Account.objects.exclude(system_role=""):
            lines = JournalLine.objects.filter(account=account)
            assert sum((ln.debit - ln.credit for ln in lines), Decimal(0)) == 0
        assert not ExternalRef.objects.filter(batch=batch).exists()
        batch.refresh_from_db()
        assert batch.status == "undone" and batch.stats["undo"]["reason"] == "Wrong conversion date"
        summary = AuditEvent.objects.get(action="audit.batch", object_label="Xero import undone")
        assert summary.meta["reason"] == "Wrong conversion date"
    again = client.post(url, {}, content_type="application/json")
    assert again.status_code == 409 and again.json()["code"] == "xero_import.undo.closed"
    with org_context(org):
        other = ImportBatch.objects.create(organisation=org, conversion_date=batch.conversion_date)
        ImportBatch.objects.filter(pk=other.pk).update(status="finalised")
    refused = client.post(
        f"/api/v1/o/{org.public_id}/imports/xero/batches/{other.public_id}/undo",
        {},
        content_type="application/json",
    )
    assert refused.status_code == 409 and refused.json()["code"] == "xero_import.undo.finalised"
