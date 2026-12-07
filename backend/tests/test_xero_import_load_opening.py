"""T-01-T33 — loader: opening balances at the conversion date via the C-05 conversion service;
the trial balance exactly (never a balancing line); an unbalanced TB blocks finalise with the
named difference (gap #47); re-import is idempotent."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.conversion.difference import difference
from numo9.conversion.models import ConversionLine
from numo9.conversion.services import current_session
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.xero_import.models import ImportRow
from tests.xero_dataset import sample
from tests.xero_import_helpers import decided_batch, import_org, run_loaders

pytestmark = pytest.mark.django_db
LOAD = ("chart_of_accounts", "contacts", "opening_balances")


def opening_only(data: object) -> list[tuple[str, str, bytes]]:
    return [f for f in data.files() if f[0] != "trial_balance" or "2026-06-30" in f[1]]  # type: ignore[attr-defined]


def test_trial_balance_becomes_the_conversion_lines() -> None:
    data = sample()
    org = import_org()
    batch = decided_batch(org, opening_only(data))
    reports = run_loaders(batch, *LOAD)
    report = reports["opening_balances"]
    assert report.counts["reject"] == 0, report.rejects
    with org_context(org):
        session = current_session(org)
        assert session is not None and session.conversion_date == dt.date(2026, 7, 1)
        lines = {
            line.account.code: line.net
            for line in ConversionLine.objects.filter(session=session, deleted_at__isnull=True)
        }
        bank = Account.objects.get(code="1010")
        assert lines[bank.code] == Decimal("25000.00")
        ar = Account.objects.get(system_role="ar")
        assert lines[ar.code] == Decimal("2390.00")  # 1130.00 + 1260.00 outstanding
        assert sum(lines.values()) == 0  # exactly the TB: it balances, nothing plugged
        assert not Account.objects.filter(system_role="suspense_conversion").exists()
        assert report.totals["difference"] == "0.00"
        assert (
            ImportRow.objects.filter(batch=batch, file__export_type="trial_balance")
            .exclude(target_id="")
            .exists()
        )
    again = run_loaders(batch, "opening_balances")["opening_balances"]
    assert (again.counts["create"], again.counts["update"]) == (0, 0)


def test_unbalanced_trial_balance_blocks_finalise_with_named_difference() -> None:
    data = sample()
    org = import_org()
    batch = decided_batch(org, opening_only(data))
    with org_context(org):
        row = ImportRow.objects.filter(
            batch=batch, file__export_type="trial_balance", parsed__account_code="1010"
        ).get()
        row.parsed = {**row.parsed, "debit": "25000.10"}
        row.save(update_fields=["parsed"])
    run_loaders(batch, *LOAD)
    with org_context(org):
        session = current_session(org)
        assert session is not None
        result = difference(session)
        assert not result.can_finalise
        assert result.difference == Decimal("0.10")
        unbalanced = [r for r in result.reasons if r.code == "conversion.unbalanced"]
        assert unbalanced and "0.10" in unbalanced[0].message
        # Never a balancing line: no suspense account, no line beyond the trial balance's.
        tb_rows = ImportRow.objects.filter(
            batch=batch, file__export_type="trial_balance", status="ok"
        ).count()
        assert ConversionLine.objects.filter(session=session, deleted_at__isnull=True).count() == (
            tb_rows
        )


def test_no_opening_trial_balance_is_a_reject() -> None:
    data = sample()
    org = import_org()
    files = [f for f in data.files() if f[0] != "trial_balance" or "2026-07-31" in f[1]]
    batch = decided_batch(org, files)
    report = run_loaders(batch, *LOAD)["opening_balances"]
    assert report.counts["reject"] == 1
    assert "2026-06-30" in report.rejects[0]["reason"]


def test_opening_is_posted_through_c05_and_refused_when_unbalanced() -> None:
    from numo9.ledger.models import JournalEntry

    data = sample()
    org = import_org()
    batch = decided_batch(org, opening_only(data))
    steps = (*LOAD, "open_receivables", "open_payables", "opening_post")
    report = run_loaders(batch, *steps)["opening_post"]
    assert report.counts["create"] == 1, report.rejects
    with org_context(org):
        session = current_session(org)
        assert session is not None and session.is_finalised
        assert JournalEntry.objects.filter(type="opening").count() == 1
    assert run_loaders(batch, "opening_post")["opening_post"].counts["skip"] == 1
    other = import_org("Unbalanced Ltd")
    tampered = decided_batch(other, opening_only(data))
    with org_context(other):
        row = ImportRow.objects.filter(
            batch=tampered, file__export_type="trial_balance", parsed__account_code="1010"
        ).get()
        row.parsed = {**row.parsed, "debit": "25000.10"}
        row.save(update_fields=["parsed"])
    refused = run_loaders(tampered, *steps)["opening_post"]
    assert refused.counts["reject"] == 1 and "0.10" in refused.rejects[0]["reason"]
