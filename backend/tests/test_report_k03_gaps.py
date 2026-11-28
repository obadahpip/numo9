"""K-03-T10 — gap-54 (docs/xero_teardown.md §9.1: no AR/AP control reconciliation) on the
historical receivables and payables fixtures: one report engine has the aged receivables and aged
payables (summary and detail) and the AR / AP control reconciliations; the control account equals
the open items (0.00), and a journal posted to it without a contact is named; every one of them
exports as PDF, XLSX and CSV with the same figures. The screen side is in
frontend/e2e/gap-54-control.spec.ts."""

from __future__ import annotations

import csv
import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.ledger.models import Account, SystemRole
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.reports.engine import registry
from numo9.tenancy.context import org_context
from tests.ap_aging_helpers import historical_payables
from tests.ar_aging_helpers import AS_AT, historical_books

pytestmark = pytest.mark.django_db
D = Decimal
REPORTS = {
    "aged_receivables_summary": "sales",
    "aged_receivables_detail": "sales",
    "ar_control_reconciliation": "sales",
    "aged_payables_summary": "purchases",
    "aged_payables_detail": "purchases",
    "ap_control_reconciliation": "purchases",
}


def client_for(books: dict[str, Any]) -> Client:
    client = Client()
    client.force_login(books["owner"])
    return client


@pytest.mark.gap("gap-54")
def test_aging_and_control_reconciliation_are_in_the_one_engine() -> None:
    for report_id, category in REPORTS.items():
        assert report_id in registry
        assert registry.get(report_id).category == category
        assert registry.get(report_id).feature == "accounting.reports.read"


@pytest.mark.gap("gap-54")
def test_control_reconciliation_shows_zero_then_names_the_journal() -> None:
    books = historical_books()
    org = books["org"]
    client = client_for(books)
    base = f"/api/v1/o/{org.public_id}/reports"
    clean = client.get(f"{base}/ar-control-reconciliation/run", {"as_of": AS_AT.isoformat()})
    assert clean.json()["totals"][0]["values"] == ["0.00"] and clean.json()["alerts"] == []
    aging = client.get(f"{base}/aged-receivables-summary/run", {"as_of": AS_AT.isoformat()})
    control = {r["key"]: r for r in clean.json()["rows"]}["control"]["values"][0]
    assert aging.json()["totals"][0]["values"][-1] == control == "1207.50"  # aging = control

    with org_context(org):
        ar = Account.objects.get(system_role=SystemRole.AR)
        Account.objects.filter(pk=ar.pk).update(require_contact=False)
        entry = post_journal(
            JournalSpec(
                date=dt.date(2026, 6, 15),
                narration="Write-off without a customer",
                lines=(
                    LineSpec(books["revenue"], debit=D("20.00")),
                    LineSpec(ar, credit=D("20.00")),
                ),
            ),
            organisation=org,
            user=books["owner"],
        )
    red = client.get(f"{base}/ar-control-reconciliation/run", {"as_of": AS_AT.isoformat()}).json()
    assert red["totals"][0]["values"] == ["-20.00"]
    named = {r["key"]: r for r in red["rows"]}[f"journal:{entry.public_id}"]
    assert named["values"] == ["-20.00"] and "Write-off without a customer" in named["label"]
    assert red["alerts"][0]["code"] == "reports.control.difference"


@pytest.mark.gap("gap-54")
def test_payables_reconcile_and_every_report_exports() -> None:
    books = historical_payables()
    org = books["org"]
    client = client_for(books)
    base = f"/api/v1/o/{org.public_id}/reports"
    params = {"as_of": AS_AT.isoformat()}
    run = client.get(f"{base}/ap-control-reconciliation/run", params).json()
    assert run["totals"][0]["values"] == ["0.00"]
    for report_id in REPORTS:
        slug = registry.get(report_id).slug
        for name in ("pdf", "xlsx", "csv"):
            answer = client.get(f"{base}/{slug}/export", {**params, "file": name})
            assert answer.status_code == 200, (slug, name, answer.content[:200])
            assert answer.content
    exported = client.get(f"{base}/aged-payables-summary/export", {**params, "file": "csv"})
    text = exported.content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert any("1370.00" in cell or "1,370.00" in cell for row in rows for cell in row)
