"""FN-03-T09 — missed-payment detector: overdue after the grace days, notification, late fee.

Acceptance: the car loan's payment 1 (1 Dec 2026, grace 5 days) isn't overdue on 6 Dec and is on
7 Dec — its posting row says overdue, the organisation's accountants are told once
(finance.loan.payment_overdue); with a late fee of 25.00 the payment posts with a fee line (Cr bank
717.88) and the bank match expects 717.88; a held payment stays held; the hourly job marks overdue
payments.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from freezegun import freeze_time

from numo9.audit.models import AuditEvent
from numo9.finance.bank_confirm import confirm_bank_match
from numo9.finance.bank_match import from_statement_line, suggest
from numo9.finance.jobs import post_due_all
from numo9.finance.models import Loan, LoanPosting, PostingStatus
from numo9.finance.overdue import mark_overdue
from numo9.finance.posting import post_payment
from numo9.notifications.models import Notification
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import chart_org
from tests.journal_helpers import people
from tests.loan_posting_helpers import active_car_loan, chequing, entry_lines, import_lines

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def with_fee(loan: Loan, fee: str) -> Loan:
    with org_context(loan.organisation):
        Loan._base_manager.filter(pk=loan.pk).update(late_fee_amount=Decimal(fee))
    loan.refresh_from_db()
    return loan


def overdue_notes(org: Organisation) -> list[Notification]:
    with org_context(org):
        return list(Notification.objects.filter(title_key="notifications.finance.payment_overdue"))


def test_overdue_after_the_grace_days_notified_once(org: Organisation) -> None:
    team = people(org)
    loan = active_car_loan(org)
    assert loan.overdue_grace_days == 5
    assert mark_overdue(org, D(2026, 12, 6)) == {"overdue": 0}
    assert mark_overdue(org, D(2026, 12, 7)) == {"overdue": 1}
    with org_context(org):
        row = LoanPosting.objects.get(loan=loan, n=1)
    assert row.status == PostingStatus.OVERDUE and row.entry is None
    assert row.payment == Decimal("692.88") and row.fee == Decimal("0.00")
    notes = overdue_notes(org)
    assert {n.recipient for n in notes} == {team["owner"], team["adviser"]}
    assert notes[0].body_params["n"] == 1 and notes[0].body_params["date"] == "2026-12-01"
    assert mark_overdue(org, D(2026, 12, 20)) == {"overdue": 0}  # told once
    assert len(overdue_notes(org)) == 2
    with org_context(org):
        assert AuditEvent.objects.filter(action="finance.loan.payment_overdue").count() == 1

    posted = post_payment(loan, 1)  # posting clears it
    assert posted.created and posted.posting.pk == row.pk
    assert posted.posting.status == PostingStatus.POSTED


def test_late_fee_is_added_when_the_overdue_payment_posts(org: Organisation) -> None:
    loan = with_fee(active_car_loan(org), "25.00")
    bank = chequing(org)
    mark_overdue(org, D(2026, 12, 10))
    with org_context(org):
        assert LoanPosting.objects.get(loan=loan, n=1).fee == Decimal("25.00")
    (late_line,) = import_lines(org, bank, [("2026-12-08", "RBC LOAN PMT 0418", "-717.88")])
    (found,) = suggest(from_statement_line(late_line))
    assert found.line.n == 1 and found.late_fee == Decimal("25.00")
    assert found.difference == 0 and found.reasons["amount"] == 40
    done = confirm_bank_match(loan, 1, from_statement_line(late_line))
    assert entry_lines(done.result.entry) == [
        (loan.loan_account.code, Decimal("489.00"), Decimal("0.00")),
        (loan.interest_account.code, Decimal("203.88"), Decimal("0.00")),
        (loan.interest_account.code, Decimal("25.00"), Decimal("0.00")),
        ("1010", Decimal("0.00"), Decimal("717.88")),
    ]
    assert done.result.posting.fee == Decimal("25.00")


def test_held_stays_held_and_the_job_marks_overdue(org: Organisation) -> None:
    loan = active_car_loan(org)
    with org_context(org):
        LockDate(organisation=org, module="gl", level="everyone", date=D(2026, 12, 31)).save()
    assert post_payment(loan, 1).held
    with freeze_time("2027-01-20 15:00:00"):
        counts = post_due_all()
    assert counts["overdue"] == 1  # payment 2 (1 Jan 2027); payment 1 stays held
    with org_context(org):
        states = dict(
            LoanPosting.objects.filter(loan=loan, kind="payment").values_list("n", "status")
        )
    assert states == {1: PostingStatus.HELD, 2: PostingStatus.OVERDUE}
