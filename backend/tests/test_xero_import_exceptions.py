"""T-01-T47 — exceptions on import: K-09 run for the organisation after the import, listed by
severity; "Create draft correcting journal" (Dr 1000 Petty Cash 994.17 / Cr 2900 Shareholder
Loan 994.17, left as a draft). REFINED: negative petty cash, journal-only expenses, all-exempt,
no BN, no lock date flagged (gap #59)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.test import Client

from numo9.ledger.models import JournalEntry, JournalLine
from numo9.tenancy.context import org_context
from numo9.xero_import.decisions import decide
from numo9.xero_import.exceptions import check_import
from numo9.xero_import.models import Decision, ImportBatch, MappingDecision
from numo9.xero_import.review import build_decisions
from tests.xero_import_helpers import OWNERS, fixture_batch, import_org, run_loaders

pytestmark = pytest.mark.django_db


def refined() -> ImportBatch:
    org = import_org("Refined Interiors Inc.")
    batch: ImportBatch = fixture_batch(
        org,
        {"chart_of_accounts": None, "manual_journals": None, "tax_rates": None},
        conversion_date=dt.date(2026, 6, 1),
    )
    with org_context(org):
        build_decisions(batch)
        for decision in MappingDecision.objects.filter(batch=batch, decision=Decision.PENDING):
            decide(decision, Decision.ACCEPTED)
    run_loaders(batch, "chart_of_accounts", "manual_journals")
    return batch


def test_refined_exceptions_listed_by_severity_with_a_draft_fix() -> None:
    batch = refined()
    org = batch.organisation
    with org_context(org):
        items = check_import(batch, user=OWNERS[org.pk])
    rules = {i["rule"] for i in items}
    assert {
        "XERO_IMPORT_NEGATIVE_CASH",
        "EXPENSE_JOURNAL_NO_CONTACT",
        "EXEMPT_ON_TAXABLE_ACCOUNT",
        "MISSING_BN",
        "MISSING_LOCK_DATE",
    } <= rules, rules
    assert "UNMAPPED_GIFI" not in rules  # every account got its GIFI decision
    order = {"critical": 0, "warning": 1, "info": 2}
    assert [order[i["severity"]] for i in items] == sorted(order[i["severity"]] for i in items)
    petty = next(i for i in items if i["rule"] == "XERO_IMPORT_NEGATIVE_CASH")
    assert petty["severity"] == "critical" and petty["amount"] == "-994.17" and petty["can_fix"]
    client = Client()
    client.force_login(OWNERS[org.pk])
    url = f"/api/v1/o/{org.public_id}/imports/xero/batches/{batch.public_id}/exceptions"
    assert client.get(url).json()["items"] == items
    made = client.post(f"{url}/fix", {"key": petty["key"]}, content_type="application/json")
    assert made.status_code == 201, made.content
    with org_context(org):
        draft = JournalEntry.objects.get(public_id=made.json()["journal"])
        assert draft.status == "draft"  # left as a draft: never posted here
        lines = {
            (ln.account.code, ln.debit, ln.credit) for ln in JournalLine.objects.filter(entry=draft)
        }
        assert lines == {
            ("1000", Decimal("994.17"), Decimal("0.00")),
            ("2900", Decimal("0.00"), Decimal("994.17")),
        }
    refused = client.post(f"{url}/fix", {"key": "local:nothing"}, content_type="application/json")
    assert refused.status_code == 400 and refused.json()["code"] == "xero_import.fix.none"
