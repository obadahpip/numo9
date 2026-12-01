"""FN-03-T03 — ``LoanPostingService.post_line``: a schedule line becomes one loan-payment journal.

Acceptance: the car loan's payment 1 posts Dr loan account 489.00 + Dr interest 203.88 / Cr bank
692.88 (type loan_payment, source the loan), the line becomes posted with its journal, the posting
row keeps the idempotency key loan + version + n; a second call posts nothing (no-op, the same
posting); after each posting the loan account's balance in the ledger equals the schedule's
closing balance; a line of an older version resolves to the active one; a lent loan mirrors;
refusals for a draft loan, a skipped line and missing accounts.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.audit.models import AuditEvent
from numo9.finance.models import (
    LoanDirection,
    LoanPosting,
    LoanScheduleLine,
    PostingSource,
    ScheduleLineStatus,
    payment_key,
)
from numo9.finance.posting import PostingRefused, post_line, post_payment
from numo9.finance.schedule import ExtraPayment, PaymentHoliday
from numo9.finance.schedules import commit, ensure_schedule
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import car_loan, chart_org
from tests.loan_posting_helpers import active_car_loan, entry_lines, line, loan_entries, owed

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def test_car_loan_payment_1_posts_once(org: Organisation) -> None:
    loan = active_car_loan(org)
    first = line(loan, 1)
    result = post_line(first)
    assert result.created
    entry = result.entry
    interest_code = loan.interest_account.code
    loan_code = loan.loan_account.code
    assert (entry.type, entry.source_type, entry.source_id, entry.date) == (
        "loan_payment",
        "finance.loan",
        str(loan.public_id),
        D(2026, 12, 1),
    )
    assert entry_lines(entry) == [
        (loan_code, Decimal("489.00"), Decimal("0.00")),
        (interest_code, Decimal("203.88"), Decimal("0.00")),
        ("1010", Decimal("0.00"), Decimal("692.88")),
    ]
    posted = line(loan, 1)
    assert posted.status == ScheduleLineStatus.POSTED and posted.posted_journal_id == entry.pk
    posting = result.posting
    assert posting.idempotency_key == payment_key(loan, 1, 1)
    assert posting.idempotency_key == f"loan:{loan.public_id}:v1:n1"
    assert (posting.payment, posting.principal, posting.interest) == (
        Decimal("692.88"),
        Decimal("489.00"),
        Decimal("203.88"),
    )
    assert posting.source == PostingSource.MANUAL

    again = post_line(first)  # the second call is a no-op
    assert not again.created and again.posting.pk == posting.pk
    assert len(loan_entries(loan)) == 1
    with org_context(org):
        assert LoanPosting.objects.filter(loan=loan).count() == 1
        assert AuditEvent.objects.filter(action="finance.loan.payment_posted").count() == 1


def test_ledger_equals_the_schedule_after_each_posting(org: Organisation) -> None:
    loan = active_car_loan(org)
    assert owed(loan) == Decimal("35000.00")
    for n in range(1, 7):
        post_payment(loan, n, source=PostingSource.SCHEDULER)
        assert owed(loan) == line(loan, n).closing
    assert owed(loan) == Decimal("32022.92")


def test_an_older_versions_line_resolves_to_the_active_version(org: Organisation) -> None:
    loan = active_car_loan(org)
    post_payment(loan, 1)
    old_two = line(loan, 2)
    commit(loan, ExtraPayment(D(2027, 1, 1), Decimal("500.00")), "Bonus to principal")
    new_two = line(loan, 2)
    assert new_two.version.version == 2 and new_two.extra == Decimal("500.00")
    result = post_line(old_two)  # v1's line 2: v2's line 2 posts (with its extra)
    assert result.posting.version == new_two.version
    assert result.posting.idempotency_key.endswith(":v2:n2")
    assert result.posting.extra == Decimal("500.00")
    assert result.posting.payment == Decimal("1192.88")
    assert owed(loan) == line(loan, 2).closing
    assert post_line(line(loan, 1)).created is False  # v1's posted line 1 copied into v2


def test_a_lent_loan_mirrors(org: Organisation) -> None:
    loan = active_car_loan(org, direction=LoanDirection.LENT)
    entry = post_payment(loan, 1).entry
    assert entry_lines(entry) == [
        (loan.loan_account.code, Decimal("0.00"), Decimal("489.00")),
        (loan.interest_account.code, Decimal("0.00"), Decimal("203.88")),
        ("1010", Decimal("692.88"), Decimal("0.00")),
    ]
    assert -owed(loan) == line(loan, 1).closing  # a receivable: debit balance


def test_refusals(org: Organisation) -> None:
    draft = car_loan(org)
    with pytest.raises(PostingRefused) as caught:
        post_payment(draft, 1)
    assert caught.value.code == "finance.posting.no_such_payment"

    loan = active_car_loan(org)
    commit(loan, PaymentHoliday(D(2027, 3, 1), 1), "Lender agreed to skip March")
    skipped = line(loan, 4)
    assert skipped.status == ScheduleLineStatus.SKIPPED
    with pytest.raises(PostingRefused) as caught:
        post_line(skipped)
    assert caught.value.code == "finance.posting.skipped"
    with pytest.raises(PostingRefused) as caught:
        post_payment(loan, 99)
    assert caught.value.code == "finance.posting.no_such_payment"

    with org_context(org):
        type(loan)._base_manager.filter(pk=loan.pk).update(status="paid_off")
    loan.refresh_from_db()
    with pytest.raises(PostingRefused) as caught:
        post_payment(loan, 1)
    assert caught.value.code == "finance.posting.not_active"
    assert "paid off" in caught.value.messages[0]
    with org_context(org):
        assert not LoanPosting.objects.filter(loan=loan).exists()
        assert not LoanScheduleLine.objects.filter(
            version__loan=loan, status=ScheduleLineStatus.POSTED
        ).exists()


def test_a_posted_line_is_immutable_and_kept_by_recalculation(org: Organisation) -> None:
    loan = active_car_loan(org)
    entry = post_payment(loan, 1).entry
    commit(loan, ExtraPayment(D(2026, 11, 20), Decimal("100.00")), "Early extra")
    kept = line(loan, 1)
    assert kept.version.version == 2  # the event's date is before payment 1, but 1 is posted
    assert kept.status == ScheduleLineStatus.POSTED and kept.posted_journal_id == entry.pk
    ensure_schedule(loan)
