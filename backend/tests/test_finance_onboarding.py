"""FN-01-T08 — existing-loan onboarding: opening balance at a date, next payment and payments
left; through the C-05 conversion balances when the date is before the conversion date.

Acceptance: a mid-life loan shows the correct remaining balance — while the conversion is a draft
(a conversion line on the loan's account) and once it is finalised (posted by the opening
journal); after a finalised conversion an adviser's correcting opening journal moves the balance
from the old account; without a conversion (or after its date) the balance is posted from an
offset account or an existing entry is linked; it is recorded once and never disbursed again.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.conversion.finalise import finalise
from numo9.conversion.models import ConversionLine
from numo9.conversion.services import set_line, start_conversion
from numo9.finance.balances import outstanding
from numo9.finance.disbursement import DisbursementRefused, disburse
from numo9.finance.models import Loan, LoanType, OpeningSource
from numo9.finance.onboarding import onboard_existing
from numo9.ledger.models import JournalEntry
from numo9.ledger.services import post_journal
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import account, car_loan, chart_org
from tests.journal_helpers import pay, people

pytestmark = pytest.mark.django_db

CONVERSION = dt.date(2026, 11, 1)
BALANCE = Decimal("36912.40")


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def equipment_loan(org: Organisation) -> Loan:
    return car_loan(
        org,
        type=LoanType.EQUIPMENT,
        principal=Decimal("48000.00"),
        nominal_annual_rate=Decimal("8.25"),
        term_months=36,
        disbursement_date=dt.date(2025, 12, 15),
        first_payment_date=dt.date(2026, 1, 15),
    )


def opened(loan: Loan, **fields: Any) -> Loan:
    values: dict[str, Any] = {
        "balance": BALANCE,
        "as_of": dt.date(2026, 10, 31),
        "next_payment_date": dt.date(2026, 11, 15),
        "remaining_payments": 26,
        **fields,
    }
    return onboard_existing(loan, **values)


def test_before_a_draft_conversion_the_balance_joins_the_conversion(org: Organisation) -> None:
    who = people(org)
    session = start_conversion(org, CONVERSION, user=who["owner"])
    loan = opened(equipment_loan(org))
    assert (loan.is_existing, loan.opening_source, loan.opening_entry) == (
        True,
        OpeningSource.CONVERSION,
        None,
    )
    assert (loan.next_payment_date, loan.remaining_payments) == (dt.date(2026, 11, 15), 26)
    with org_context(org):
        line = ConversionLine.objects.get(session=session, account=loan.loan_account)
    assert (line.debit, line.credit, line.contact_id) == (Decimal("0"), BALANCE, loan.contact_id)
    assert outstanding(loan) == BALANCE  # mid-life loan shows the right remaining balance

    set_line(session, account(org, "1010"), debit=BALANCE)
    finalise(session, who["owner"])
    assert outstanding(loan) == BALANCE  # now posted by the opening journal
    with org_context(org):
        assert AuditEvent.objects.filter(action="finance.loan.opened").count() == 1

    with pytest.raises(DisbursementRefused) as caught:
        disburse(loan, not_duplicate=True)
    assert caught.value.code == "finance.loan.already_opened"
    with pytest.raises(DisbursementRefused) as caught:
        opened(loan)
    assert caught.value.code == "finance.loan.already_opened"


def test_after_a_finalised_conversion_an_adviser_corrects(org: Organisation) -> None:
    who = people(org)
    session = start_conversion(org, CONVERSION, user=who["owner"])
    old = account(org, "2710")  # where the old books carried the loan
    set_line(session, old, credit=BALANCE)
    set_line(session, account(org, "1010"), debit=BALANCE)
    finalise(session, who["owner"])
    loan = equipment_loan(org)
    with pytest.raises(DisbursementRefused) as caught:
        opened(loan, user=who["adviser"])
    assert caught.value.code == "finance.loan.offset_account_required"
    loan = opened(loan, offset_account=old, user=who["adviser"])
    assert loan.opening_source == OpeningSource.POSTED and loan.opening_entry is not None
    assert loan.opening_entry.is_opening  # a correcting opening journal (C-05-T07)
    assert outstanding(loan) == BALANCE


def test_without_a_conversion_the_balance_is_posted_from_an_offset(org: Organisation) -> None:
    loan = equipment_loan(org)
    with org_context(org):
        before = JournalEntry.objects.count()
    loan = opened(loan, offset_account=account(org, "2710"))
    with org_context(org):
        assert JournalEntry.objects.count() == before + 1
        entry = JournalEntry.objects.get(pk=loan.opening_entry_id)
    assert (entry.date, entry.source_type) == (dt.date(2026, 10, 31), "finance.loan")
    assert loan.opening_source == OpeningSource.POSTED
    assert outstanding(loan) == BALANCE


def test_an_entry_holding_the_balance_is_linked(org: Organisation) -> None:
    loan = equipment_loan(org)
    with org_context(org):
        held = post_journal(
            pay(account(org, "2710"), loan.loan_account, str(BALANCE), dt.date(2026, 10, 31)),
            organisation=org,
            user=None,
        )
        before = JournalEntry.objects.count()
    loan = opened(loan, link_entry=held)
    with org_context(org):
        assert JournalEntry.objects.count() == before
    assert (loan.opening_source, loan.opening_entry) == (OpeningSource.LINKED, held)
    assert outstanding(loan) == BALANCE


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"balance": Decimal("0")}, "finance.loan.opening_balance_required"),
        ({"balance": Decimal("48000.01")}, "finance.loan.opening_balance_too_high"),
        ({"as_of": dt.date(2025, 12, 1)}, "finance.loan.opening_before_disbursement"),
        ({"next_payment_date": dt.date(2026, 10, 31)}, "finance.loan.next_payment_before_balance"),
        ({"remaining_payments": 37}, "finance.loan.remaining_payments_range"),
        ({"remaining_payments": 0}, "finance.loan.remaining_payments_range"),
    ],
)
def test_refusals(org: Organisation, fields: dict[str, Any], code: str) -> None:
    loan = equipment_loan(org)
    with pytest.raises(DisbursementRefused) as caught:
        opened(loan, offset_account=account(org, "2710"), **fields)
    assert caught.value.code == code
