"""T-01-T40 — loader: manual journals line by line via C-02 (journal type general, no contact,
narration and date, tax code per line, Xero posted-by / posted-on in the audit event): REFINED
journals #1 417.22 and #2 576.95, Petty Cash −994.17."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.audit.models import AuditEvent
from numo9.ledger.models import Account, JournalEntry, JournalLine
from numo9.tenancy.context import org_context
from tests.xero_import_helpers import fixture_batch, import_org, run_loaders

pytestmark = pytest.mark.django_db


def test_refined_journals_line_by_line() -> None:
    from numo9.xero_import.decisions import decide
    from numo9.xero_import.models import Decision, MappingDecision
    from numo9.xero_import.review import build_decisions

    org = import_org("Refined Interiors Inc.")
    batch = fixture_batch(
        org,
        {"chart_of_accounts": None, "manual_journals": None, "tax_rates": None},
        conversion_date=dt.date(2026, 6, 1),
    )
    with org_context(org):
        build_decisions(batch)
        for decision in MappingDecision.objects.filter(batch=batch, decision=Decision.PENDING):
            decide(decision, Decision.ACCEPTED)
    reports = run_loaders(batch, "chart_of_accounts", "manual_journals")
    report = reports["manual_journals"]
    assert report.counts == {"create": 2, "update": 0, "skip": 0, "reject": 0}, report.rejects
    with org_context(org):
        entries = list(
            JournalEntry.objects.filter(source_type="xero_import.manual_journal").order_by("date")
        )
        assert [e.date for e in entries] == [dt.date(2026, 6, 3), dt.date(2026, 6, 15)]
        totals = [
            sum((ln.debit for ln in JournalLine.objects.filter(entry=e)), Decimal(0))
            for e in entries
        ]
        assert totals == [Decimal("417.22"), Decimal("576.95")]
        for entry in entries:
            assert entry.type == "manual" and entry.journal_type == "general"
            lines = JournalLine.objects.filter(entry=entry)
            assert all(line.contact_id is None for line in lines)  # as in Xero
            assert all(line.tax_code for line in lines)  # the Xero rate's Numo9 code
        petty = Account.objects.get(code="1000")
        balance = sum(
            (ln.debit - ln.credit for ln in JournalLine.objects.filter(account=petty)), Decimal(0)
        )
        assert balance == Decimal("-994.17")
        posted = AuditEvent.objects.filter(action="ledger.journalentry.posted").order_by(
            "created_at"
        )
        assert posted.count() == 2
        assert posted.first().meta["xero_posted_by"] == "Sample Bookkeeper"  # type: ignore[union-attr]
        first = posted.first()
        assert first is not None
        assert first.meta["import_source"] == "xero_import"
        assert first.meta["import_file"] == "refined_manual_journals.csv"
    again = run_loaders(batch, "manual_journals")["manual_journals"]
    assert (again.counts["create"], again.counts["skip"]) == (0, 2)
