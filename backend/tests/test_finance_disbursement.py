"""FN-01-T07 — disbursement service: Dr bank (or clearing) / Cr loan liability through
``post_journal()``, or a link to an existing posted entry; never posted twice.

Acceptance: disbursing posts one balanced journal (type loan_disbursement — FN-03-T02 — source
finance.loan) and a second attempt is refused naming it; linking an existing entry posts nothing
new; the duplicate detector stops a disbursement already in the books unless confirmed; lent loans
mirror; refusals for missing accounts, closed loans and foreign currency.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.audit.models import AuditEvent
from numo9.finance.disbursement import (
    DisbursementRefused,
    disburse,
    link_disbursement,
    possible_duplicates,
)
from numo9.finance.models import LoanStatus
from numo9.ledger.balances import balances
from numo9.ledger.models import JournalEntry, JournalLine
from numo9.ledger.services import post_journal
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import account, car_loan, chart_org
from tests.journal_helpers import pay

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def entry_count(org: Organisation) -> int:
    with org_context(org):
        return int(JournalEntry.objects.count())


def balance(org: Organisation, code: str) -> Decimal:
    acc = account(org, code)
    with org_context(org):
        return balances("accounting", accounts=[acc.pk]).get(acc.pk, Decimal("0.00"))


def test_disbursement_posts_once(org: Organisation) -> None:
    loan = car_loan(org)
    before = entry_count(org)
    done = disburse(loan)
    assert entry_count(org) == before + 1
    entry = done.disbursement_entry
    assert entry is not None
    with org_context(org):
        lines = list(
            JournalLine.objects.filter(entry=entry)
            .order_by("line_no")
            .values_list("account__code", "debit", "credit")
        )
        assert (entry.type, entry.source_type, entry.source_id, entry.date) == (
            "loan_disbursement",
            "finance.loan",
            str(loan.public_id),
            dt.date(2026, 11, 15),
        )
        assert AuditEvent.objects.filter(action="finance.loan.disbursed").count() == 1
    assert lines == [
        ("1010", Decimal("35000.00"), Decimal("0.00")),
        ("2701", Decimal("0.00"), Decimal("35000.00")),
    ]
    assert balance(org, "2701") == Decimal("-35000.00")  # credit balance: owed
    assert done.disbursement_account == account(org, "1010") and not done.disbursement_linked

    with pytest.raises(DisbursementRefused) as caught:
        disburse(done, not_duplicate=True)
    assert caught.value.code == "finance.loan.already_disbursed"
    assert f"JE-{entry.number:06d}" in caught.value.messages[0]
    with pytest.raises(DisbursementRefused):
        link_disbursement(done, entry)
    assert entry_count(org) == before + 1  # still one posting


def test_dealer_paid_directly_goes_to_a_clearing_account(org: Organisation) -> None:
    loan = car_loan(org)
    clearing = account(org, "1020")  # stands for the dealer / clearing account
    done = disburse(loan, account=clearing, date=dt.date(2026, 11, 14))
    assert done.disbursement_account == clearing
    assert balance(org, "1020") == Decimal("35000.00")


def test_linking_an_existing_entry_posts_nothing(org: Organisation) -> None:
    loan = car_loan(org)
    with org_context(org):
        existing = post_journal(
            pay(account(org, "1010"), loan.loan_account, "35000.00", dt.date(2026, 11, 15)),
            organisation=org,
            user=None,
        )
    before = entry_count(org)
    done = link_disbursement(loan, existing)
    assert entry_count(org) == before  # nothing new
    assert done.disbursement_entry == existing and done.disbursement_linked
    assert done.disbursement_account == account(org, "1010")
    assert balance(org, "2701") == Decimal("-35000.00")
    with pytest.raises(DisbursementRefused) as caught:
        disburse(done, not_duplicate=True)
    assert caught.value.code == "finance.loan.already_disbursed"


def test_an_entry_without_the_loan_amount_on_the_loan_account_is_refused(
    org: Organisation,
) -> None:
    loan = car_loan(org)
    with org_context(org):
        other = post_journal(
            pay(account(org, "1010"), account(org, "2710"), "35000.00", dt.date(2026, 11, 15)),
            organisation=org,
            user=None,
        )
    with pytest.raises(DisbursementRefused) as caught:
        link_disbursement(loan, other)
    assert caught.value.code == "finance.loan.entry_mismatch"


def test_an_entry_is_the_disbursement_of_one_loan_only(org: Organisation) -> None:
    first = car_loan(org)
    second = car_loan(org, loan_account=first.loan_account, provision=False)
    with org_context(org):
        existing = post_journal(
            pay(account(org, "1010"), first.loan_account, "35000.00", dt.date(2026, 11, 15)),
            organisation=org,
            user=None,
        )
    link_disbursement(first, existing)
    with pytest.raises(DisbursementRefused) as caught:
        link_disbursement(second, existing)
    assert caught.value.code == "finance.loan.entry_taken"


def test_duplicate_detector_on_amount_and_date(org: Organisation) -> None:
    loan = car_loan(org)
    with org_context(org):
        already = post_journal(
            pay(account(org, "1010"), account(org, "2710"), "35000.00", dt.date(2026, 11, 13)),
            organisation=org,
            user=None,
        )
    assert possible_duplicates(loan, account(org, "1010"), dt.date(2026, 11, 15)) == [already]
    assert possible_duplicates(loan, account(org, "1010"), dt.date(2026, 12, 15)) == []
    with pytest.raises(DisbursementRefused) as caught:
        disburse(loan)
    assert caught.value.code == "finance.loan.possible_duplicate"
    assert f"JE-{already.number:06d}" in caught.value.messages[0]
    assert disburse(loan, not_duplicate=True).disbursement_entry is not None


def test_a_lent_loan_mirrors(org: Organisation) -> None:
    loan = car_loan(org, direction="lent", type="term")
    done = disburse(loan)
    with org_context(org):
        lines = list(
            JournalLine.objects.filter(entry=done.disbursement_entry)
            .order_by("line_no")
            .values_list("account__code", "debit", "credit")
        )
    assert lines == [
        (loan.loan_account.code, Decimal("35000.00"), Decimal("0.00")),
        ("1010", Decimal("0.00"), Decimal("35000.00")),
    ]


def test_refusals(org: Organisation) -> None:
    unprovisioned = car_loan(org, provision=False)
    with pytest.raises(DisbursementRefused) as caught:
        disburse(unprovisioned)
    assert caught.value.code == "finance.loan.accounts_missing"

    usd = car_loan(org, currency="USD")
    with pytest.raises(DisbursementRefused) as caught:
        disburse(usd)
    assert caught.value.code == "finance.loan.foreign_currency"

    to_itself = car_loan(org)
    with pytest.raises(DisbursementRefused) as caught:
        disburse(to_itself, account=to_itself.loan_account)
    assert caught.value.code == "finance.loan.disbursement_account_is_loan"

    closed = car_loan(org)
    with org_context(org):
        closed.status = LoanStatus.PAID_OFF
        closed.save()
    with pytest.raises(DisbursementRefused) as caught:
        disburse(closed)
    assert caught.value.code == "finance.loan.closed"
