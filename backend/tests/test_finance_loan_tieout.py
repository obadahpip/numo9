"""FN-03-T12 — loan tie-out: loan account balance in the ledger = the schedule's balance after the
payments posted.

Acceptance: the loan fixture (payments by the daily job, a bank match with extra principal and a
new schedule version, an accrual and its reversal — through the real services) ties out with 0
difference — ``manage.py tieout_loans --load`` passes; an injected mismatch (a 0.01 manual journal
to the loan account) fails the command (exit 1) and is flagged by the exceptions rule
LOAN_SCHEDULE_MISMATCH registered in the K-09 registry (critical, one finding per loan).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from io import StringIO
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from django.core.management import CommandError, call_command

from numo9.assurance.rules.base import evaluate, registry
from numo9.finance.fixtures import load_fixture
from numo9.finance.models import LoanScheduleVersion
from numo9.finance.tieout import differences, tieout
from numo9.tenancy.context import org_context

pytestmark = pytest.mark.django_db
NOW = dt.datetime(2027, 4, 2, 12, tzinfo=ZoneInfo("America/Toronto"))
REPO = Path(__file__).resolve().parents[2]


def test_fixture_ties_out_with_zero_difference() -> None:
    org = load_fixture()
    (row,) = tieout(org)
    assert row.last_posted == 4
    # 35,000.00 − 489.00 − 491.85 − 494.72 − (497.60 + 50.00 extra)
    assert row.schedule == Decimal("32976.83") and row.ledger == row.schedule
    assert row.difference == 0 and differences(org) == []
    with org_context(org):
        assert LoanScheduleVersion.objects.filter(loan=row.loan).count() == 2
    assert evaluate(org, "LOAN_SCHEDULE_MISMATCH", now=NOW) == []


def test_command_passes_on_the_fixture() -> None:
    out = StringIO()
    call_command("tieout_loans", "--load", stdout=out)
    assert "ok   Loan tie-out fixture" in out.getvalue()
    assert "ledger = schedule" in out.getvalue()


def test_injected_mismatch_is_flagged() -> None:
    out = StringIO()
    with pytest.raises(CommandError, match="1 loan"):
        call_command("tieout_loans", "--load", "--inject-mismatch", stdout=out)
    assert "FAIL" in out.getvalue() and "difference -0.01" in out.getvalue()


def test_exceptions_rule_flags_the_mismatch() -> None:
    org = load_fixture(inject_mismatch=True)
    (finding,) = evaluate(org, "LOAN_SCHEDULE_MISMATCH", now=NOW)
    rule = registry.get("LOAN_SCHEDULE_MISMATCH")
    assert rule.default_severity == "critical"
    assert type(rule).__module__ == "numo9.finance.rules"
    assert finding.subject_type == "finance.Loan"
    assert finding.details["difference"] == "-0.01"
    text = rule.explain(finding.details)
    assert "Vehicle loan — RBC Royal Bank" in text and "32,976.83" in text
    page = (REPO / "docs" / "specs" / "assurance-rules.md").read_text(encoding="utf-8")
    assert "| `LOAN_SCHEDULE_MISMATCH` |" in page
