"""FN-03-T08 — confirm a bank line as a loan payment: the split posts, differences are explicit.

Acceptance: the 742.88 statement line of 1 Feb 2028 (payment 15 is 692.88) confirmed with "extra
principal" creates an FN-02 extra-payment event of 50.00 for payment 15 and schedule version 2,
posts Dr loan 580.43 + Dr interest 162.45 / Cr bank 742.88 dated the bank line, matches the
statement line to it, and the ledger equals the new schedule; an exact line posts the scheduled
split (a bank rule's draft coding voided and unlinked); a fee goes to interest expense; a shortfall
to the chosen variance account; a posted spend-money transaction is voided and replaced by the
split; a difference without a choice and a second confirmation are refused.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.banking.models import (
    BankTransaction,
    BankTransactionStatus,
    StatementLine,
    StatementLineStatus,
)
from numo9.banking.transactions import MoneyLine, MoneySpec, record_bank_transaction
from numo9.finance.bank_confirm import Difference, confirm_bank_match
from numo9.finance.bank_match import from_bank_transaction, from_statement_line
from numo9.finance.models import (
    Loan,
    LoanScheduleEvent,
    LoanScheduleVersion,
    PostingSource,
)
from numo9.finance.posting import PostingRefused, post_payment
from numo9.ledger.models import JournalEntry
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import account, chart_org
from tests.journal_helpers import people
from tests.loan_posting_helpers import (
    active_car_loan,
    chequing,
    entry_lines,
    import_lines,
    ledger_balance,
    line,
    owed,
)

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def posted_through(org: Organisation, last: int) -> Loan:
    loan = active_car_loan(org)
    for n in range(1, last + 1):
        post_payment(loan, n)
    return loan


def stored(org: Organisation, item: StatementLine) -> StatementLine:
    with org_context(org):
        found: StatementLine = StatementLine.objects.get(pk=item.pk)
        return found


def test_742_88_with_50_extra_creates_the_event_and_a_new_version(org: Organisation) -> None:
    owner = people(org)["owner"]
    loan = posted_through(org, 14)
    bank = chequing(org)
    (bank_line,) = import_lines(org, bank, [("2028-02-01", "RBC LOAN PMT 0418", "-742.88")])
    with pytest.raises(PostingRefused) as caught:
        confirm_bank_match(loan, 15, from_statement_line(bank_line))
    assert caught.value.code == "finance.posting.difference_choice_required"
    assert caught.value.messages[0] == (
        "The bank line is 742.88, 50.00 more than payment 15 (692.88). Choose where the "
        "difference goes: extra principal, a loan fee or a variance account."
    )

    done = confirm_bank_match(
        loan, 15, from_statement_line(bank_line), difference=Difference.EXTRA, user=owner
    )
    assert done.version == 2 and done.difference == Decimal("50.00") and done.choice == "extra"
    with org_context(org):
        event = LoanScheduleEvent.objects.get(loan=loan)
        assert (event.kind, event.amount, event.from_n) == ("extra_payment", Decimal("50.00"), 15)
        assert event.version.version == 2 and event.version.active
        assert LoanScheduleVersion.objects.filter(loan=loan).count() == 2
    entry = done.result.entry
    assert entry.date == D(2028, 2, 1) and entry.type == "loan_payment"
    assert entry_lines(entry) == [
        (loan.loan_account.code, Decimal("580.43"), Decimal("0.00")),
        (loan.interest_account.code, Decimal("162.45"), Decimal("0.00")),
        ("1010", Decimal("0.00"), Decimal("742.88")),
    ]
    posting = done.result.posting
    assert posting.source == PostingSource.BANK_MATCH and posting.statement_line == bank_line
    assert posting.extra == Decimal("50.00") and posting.payment == Decimal("742.88")
    fifteen = line(loan, 15)
    assert fifteen.version.version == 2 and fifteen.posted_journal_id == entry.pk
    assert owed(loan) == fifteen.closing == Decimal("27308.15")  # 27,888.58 − 580.43
    after = stored(org, bank_line)
    assert after.reconciled and after.status == StatementLineStatus.MATCHED

    with pytest.raises(PostingRefused) as caught:
        confirm_bank_match(loan, 15, from_statement_line(after), difference="extra")
    assert caught.value.code == "finance.posting.bank_line_used"


def test_exact_line_with_a_rules_draft_coding(org: Organisation) -> None:
    loan = active_car_loan(org)
    bank = chequing(org)
    (bank_line,) = import_lines(org, bank, [("2026-12-02", "RBC LOAN PMT 0418", "-692.88")])
    with org_context(org):
        draft = record_bank_transaction(
            MoneySpec(
                "spend",
                bank,
                bank_line.date,
                [MoneyLine(account(org, "6080"), Decimal("692.88"))],
                tax_mode="no_tax",
            ),
            draft=True,
        )
        StatementLine.objects.filter(pk=bank_line.pk).update(
            bank_transaction=draft, status=StatementLineStatus.CODED
        )
    done = confirm_bank_match(loan, 1, from_statement_line(stored(org, bank_line)))
    assert done.difference == 0 and done.version is None
    assert entry_lines(done.result.entry) == [
        (loan.loan_account.code, Decimal("489.00"), Decimal("0.00")),
        (loan.interest_account.code, Decimal("203.88"), Decimal("0.00")),
        ("1010", Decimal("0.00"), Decimal("692.88")),
    ]
    with org_context(org):
        draft.refresh_from_db()
    assert draft.status == BankTransactionStatus.VOIDED
    after = stored(org, bank_line)
    assert after.bank_transaction_id is None and after.status == StatementLineStatus.MATCHED
    assert ledger_balance(org, account(org, "6080").pk) == Decimal("0.00")


def test_fee_and_variance(org: Organisation) -> None:
    loan = active_car_loan(org)
    bank = chequing(org)
    fee_line, short_line = import_lines(
        org,
        bank,
        [("2026-12-01", "RBC LOAN PMT 0418", "-717.88"), ("2027-01-01", "RBC LOAN PMT", "-690.00")],
    )
    fee = confirm_bank_match(loan, 1, from_statement_line(fee_line), difference=Difference.FEE)
    assert entry_lines(fee.result.entry) == [
        (loan.loan_account.code, Decimal("489.00"), Decimal("0.00")),
        (loan.interest_account.code, Decimal("203.88"), Decimal("0.00")),
        (loan.interest_account.code, Decimal("25.00"), Decimal("0.00")),
        ("1010", Decimal("0.00"), Decimal("717.88")),
    ]
    with pytest.raises(PostingRefused) as caught:
        confirm_bank_match(loan, 2, from_statement_line(short_line), difference="extra")
    assert caught.value.code == "finance.posting.shortfall_needs_variance"
    with pytest.raises(PostingRefused) as caught:
        confirm_bank_match(loan, 2, from_statement_line(short_line), difference="variance")
    assert caught.value.code == "finance.posting.variance_account_required"
    rounding = account(org, "6030")
    short = confirm_bank_match(
        loan,
        2,
        from_statement_line(short_line),
        difference=Difference.VARIANCE,
        variance_account=rounding,
    )
    assert entry_lines(short.result.entry) == [
        (loan.loan_account.code, Decimal("491.85"), Decimal("0.00")),
        (loan.interest_account.code, Decimal("201.03"), Decimal("0.00")),
        ("6030", Decimal("0.00"), Decimal("2.88")),
        ("1010", Decimal("0.00"), Decimal("690.00")),
    ]
    assert owed(loan) == line(loan, 2).closing  # the schedule still ties out


def test_a_posted_spend_is_voided_and_replaced_by_the_split(org: Organisation) -> None:
    loan = active_car_loan(org)
    bank = chequing(org)
    before = ledger_balance(org, account(org, "1010").pk)
    with org_context(org):
        spend = record_bank_transaction(
            MoneySpec(
                "spend",
                bank,
                D(2026, 12, 1),
                [MoneyLine(account(org, "6080"), Decimal("692.88"))],
                contact=loan.contact,
                tax_mode="no_tax",
            )
        )
    done = confirm_bank_match(loan, 1, from_bank_transaction(spend))
    with org_context(org):
        spend = BankTransaction.objects.get(pk=spend.pk)
        assert spend.status == BankTransactionStatus.VOIDED
        assert JournalEntry.objects.filter(reversal_of=spend.journal_entry).exists()
    assert done.result.posting.bank_transaction == spend
    assert ledger_balance(org, account(org, "6080").pk) == Decimal("0.00")
    assert ledger_balance(org, account(org, "1010").pk) == before - Decimal("692.88")
    assert owed(loan) == line(loan, 1).closing
