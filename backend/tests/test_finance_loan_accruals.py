"""FN-03-T06 — month-end accrual of loan interest, reversed on the next period's first day.

Acceptance: at 31 Dec 2026 the car loan accrues payment 2's interest for 30 of its 31 days —
201.03 × 30 / 31 = 194.55 — Dr interest expense / Cr accrued interest, type loan_accrual,
category Adjusting, dated 31 Dec, reversed automatically on 1 Jan 2027 (C-03 job, freezegun); at
30 Nov payment 1's 15 of 16 days (203.88 × 15 / 16 = 191.14); posted once; nothing when the
organisation's setting is off; the hourly job accrues each organisation's last month end; a lent
loan mirrors; a locked month end is held.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from freezegun import freeze_time

from numo9.finance.accruals import accrual_for, finance_settings, post_accrual, post_accruals
from numo9.finance.jobs import post_due_all
from numo9.finance.models import LoanDirection, LoanPosting, PostingKind, PostingStatus
from numo9.ledger.models import JournalEntry, JournalStatus
from numo9.ledger.reversals import post_due_reversals
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import chart_org
from tests.loan_posting_helpers import active_car_loan, entry_lines, ledger_balance, loan_entries

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def test_month_end_accrual_is_exact_and_reversed_on_the_first(org: Organisation) -> None:
    loan = active_car_loan(org)
    found = accrual_for(loan, D(2026, 12, 31))
    assert found is not None
    assert (found.n, found.start, found.days, found.period_days) == (2, D(2026, 12, 1), 30, 31)
    assert found.line_interest == Decimal("201.03") and found.amount == Decimal("194.55")

    assert post_accruals(org, D(2027, 1, 1)) == {
        "accrued": 1,
        "accrual_held": 0,
        "accrual_failed": 0,
    }
    (entry,) = loan_entries(loan, "loan_accrual")
    assert (entry.date, entry.journal_type, entry.auto_reverse_on) == (
        D(2026, 12, 31),
        "adjusting",
        D(2027, 1, 1),
    )
    assert entry_lines(entry) == [
        (loan.interest_account.code, Decimal("194.55"), Decimal("0.00")),
        (loan.accrued_interest_account.code, Decimal("0.00"), Decimal("194.55")),
    ]
    with org_context(org):
        posting = LoanPosting.objects.get(loan=loan, kind=PostingKind.ACCRUAL)
    assert posting.idempotency_key == f"loan:{loan.public_id}:accrual:2026-12-31"
    assert (posting.period_end, posting.reverse_on, posting.interest) == (
        D(2026, 12, 31),
        D(2027, 1, 1),
        Decimal("194.55"),
    )
    assert ledger_balance(org, loan.accrued_interest_account_id) == Decimal("-194.55")
    assert post_accruals(org, D(2027, 1, 20))["accrued"] == 0  # once

    with freeze_time("2027-01-01 12:00:00"):
        assert post_due_reversals() == 1
    with org_context(org):
        entry.refresh_from_db()
        assert entry.status == JournalStatus.REVERSED
        reversal = JournalEntry.objects.get(reversal_of=entry)
    assert reversal.date == D(2027, 1, 1)
    assert ledger_balance(org, loan.accrued_interest_account_id) == Decimal("0.00")


def test_first_period_accrual_from_the_disbursement(org: Organisation) -> None:
    loan = active_car_loan(org)
    result = post_accrual(loan, D(2026, 11, 30))
    assert result is not None and result.created
    assert result.posting.interest == Decimal("191.14")  # 203.88 × 15 / 16
    assert accrual_for(loan, D(2026, 11, 15)) is None  # the loan starts that day
    assert accrual_for(loan, D(2031, 12, 31)) is None  # paid off by then


def test_setting_off_accrues_nothing(org: Organisation) -> None:
    loan = active_car_loan(org)
    settings = finance_settings(org)
    assert settings.accrue_loan_interest  # on by default
    with org_context(org):
        settings.accrue_loan_interest = False
        settings.save()
    assert post_accruals(org, D(2027, 1, 1))["accrued"] == 0
    assert loan_entries(loan, "loan_accrual") == []


def test_the_hourly_job_accrues_the_last_month_end(org: Organisation) -> None:
    loan = active_car_loan(org)
    with freeze_time("2027-01-01 06:00:00"):  # 1 January in Toronto
        assert post_due_all()["accrued"] == 1
        assert post_due_all()["accrued"] == 0
        assert post_due_reversals() == 1
    (entry,) = loan_entries(loan, "loan_accrual")
    assert entry.date == D(2026, 12, 31)


def test_lent_loan_mirrors_and_a_locked_month_end_is_held(org: Organisation) -> None:
    lent = active_car_loan(org, direction=LoanDirection.LENT)
    result = post_accrual(lent, D(2026, 12, 31))
    assert result is not None
    assert entry_lines(result.entry) == [
        (lent.accrued_interest_account.code, Decimal("194.55"), Decimal("0.00")),
        (lent.interest_account.code, Decimal("0.00"), Decimal("194.55")),
    ]
    borrowed = active_car_loan(org, reference="VL-2")
    with org_context(org):
        LockDate(organisation=org, module="gl", level="everyone", date=D(2027, 1, 31)).save()
    held = post_accrual(borrowed, D(2027, 1, 31))
    assert held is not None and held.held
    assert held.posting.status == PostingStatus.HELD
    assert "lock date is 2027-01-31" in held.posting.hold_message
