"""FN-03-T04 — a loan payment dated in a locked period is held with a reason, never moved.

Acceptance: with the GL locked through 31 Dec 2026, payment 1 (1 Dec 2026) is held — no journal,
the line stays scheduled, the posting row says "held" with the lock's own message naming the lock
(module, date, level) — and the organisation's accountants (owner, assigned practice accountant)
are notified once; a second attempt under the same lock posts nothing and notifies nobody again;
once the lock moves the payment posts on its own date. A Bank lock and a closed period hold too.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.audit.models import AuditEvent
from numo9.finance.models import LoanPosting, PostingStatus, ScheduleLineStatus
from numo9.finance.posting import post_payment
from numo9.notifications.models import Notification
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import chart_org
from tests.journal_helpers import people
from tests.loan_posting_helpers import active_car_loan, line, loan_entries, owed

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def lock(org: Organisation, module: str, day: dt.date) -> LockDate:
    with org_context(org):
        row = LockDate(organisation=org, module=module, level="everyone", date=day)
        row.save()
        return row


def notifications(org: Organisation) -> list[Notification]:
    with org_context(org):
        return list(
            Notification.objects.filter(title_key="notifications.finance.payment_held").order_by(
                "pk"
            )
        )


def test_locked_payment_is_held_with_the_locks_message(org: Organisation) -> None:
    team = people(org)
    loan = active_car_loan(org)
    gl_lock = lock(org, "gl", D(2026, 12, 31))

    result = post_payment(loan, 1)
    assert result.held and not result.created and result.entry is None
    held = result.posting
    assert held.status == PostingStatus.HELD and held.hold_code == "lock.violation"
    assert held.date == D(2026, 12, 1) and held.payment == Decimal("692.88")
    message = held.hold_message
    assert message.startswith("Payment 1 of Vehicle loan — RBC Royal Bank (2026-12-01, 692.88)")
    assert "The General ledger lock date is 2026-12-31 (everyone)" in message
    assert "never moves it to another date" in message
    assert loan_entries(loan) == []
    assert line(loan, 1).status == ScheduleLineStatus.SCHEDULED
    assert owed(loan) == Decimal("35000.00")

    sent = notifications(org)
    assert {n.recipient for n in sent} == {team["owner"], team["adviser"]}
    assert sent[0].body_params["n"] == 1 and "2026-12-31" in sent[0].body_params["reason"]
    assert sent[0].link.endswith(f"/finance/loans/{loan.public_id}?tab=postings")

    again = post_payment(loan, 1)  # the daily job tries again: still held, nobody told twice
    assert again.held and again.posting.pk == held.pk
    assert len(notifications(org)) == 2
    with org_context(org):
        assert AuditEvent.objects.filter(action="finance.loan.payment_held").count() == 1

    with org_context(org):
        LockDate.objects.filter(pk=gl_lock.pk).update(date=D(2026, 11, 30))
    posted = post_payment(loan, 1)
    assert posted.created and not posted.held
    assert posted.posting.pk == held.pk and posted.posting.status == PostingStatus.POSTED
    assert posted.posting.hold_message == ""
    assert posted.entry.date == D(2026, 12, 1)  # on its own date, never moved
    assert owed(loan) == Decimal("34511.00")
    with org_context(org):
        assert LoanPosting.objects.filter(loan=loan).count() == 1


def test_a_bank_lock_and_a_closed_period_hold_too(org: Organisation) -> None:
    loan = active_car_loan(org)
    lock(org, "bank", D(2026, 12, 15))
    result = post_payment(loan, 1)
    assert result.held
    assert "Bank" in result.posting.hold_message and "2026-12-15" in result.posting.hold_message

    from numo9.ledger import periods

    def closed(organisation: Organisation, day: dt.date) -> periods.ClosedPeriod | None:
        if D(2027, 1, 1) <= day <= D(2027, 1, 31):
            return periods.ClosedPeriod(D(2027, 1, 1), D(2027, 1, 31), "December close")
        return None

    periods.register_period_check(closed)
    try:
        second = post_payment(loan, 2)
    finally:
        periods.unregister_period_check(closed)
    assert second.held and second.posting.hold_code == "ledger.period.closed"
