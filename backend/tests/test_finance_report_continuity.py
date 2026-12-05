"""FN-05-T03 — loan continuity report service (per book, per loan, period) with the current /
long-term split.

Acceptance: closing = GL liability per book on the fixture. The FN-03 tie-out fixture (car loan
35,000.00 disbursed 15 Nov 2026, payments 1–4 posted, a 31 Mar 2027 accrual) rolls forward from
0.00 to 32,976.83 = the loan account in the GL = the schedule after the posted payments; a tax-only
journal on the loan account moves the tax book's closing (and its GL) but not the accounting book's;
current portion = Σ principal of the active schedule due within 12 months of the report date;
a line of credit and a shareholder loan on a current account are current in full; a loan that
starts after the report date is excluded.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum

from numo9.finance.disbursement import disburse
from numo9.finance.fixtures import load_fixture
from numo9.finance.models import (
    Loan,
    LoanPosting,
    LoanScheduleLine,
    LoanStatus,
    LoanType,
    PostingKind,
)
from numo9.finance.reports.continuity import continuity, horizon
from numo9.finance.revolving import record_draw, record_repayment
from numo9.ledger.models import Account, Book, JournalCategory
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from tests.finance_helpers import car_loan, chart_org

pytestmark = pytest.mark.django_db
D = Decimal
START, END = dt.date(2026, 11, 1), dt.date(2027, 3, 31)


def _only(result: Any) -> Any:
    (roll,) = result.borrowed
    return roll


def test_closing_ties_to_the_gl_and_the_schedule() -> None:
    org = load_fixture()
    result = continuity(org, START, END)
    roll = _only(result)
    assert roll.opening == D("0.00")
    assert roll.additions == D("35000.00")
    # 489.00 + 491.85 + 494.72 + (497.60 + 50.00 extra)
    assert roll.repaid == D("2023.17")
    assert roll.closing == D("32976.83") == result.gl["borrowed"]
    assert result.difference("borrowed") == D("0.00")
    assert roll.schedule == roll.closing and result.warnings == []
    with org_context(org):
        loan = roll.loan
        paid = LoanPosting.objects.filter(loan=loan, kind=PostingKind.PAYMENT).aggregate(
            t=Sum("interest")
        )["t"]
        accrued = LoanPosting.objects.get(loan=loan, kind=PostingKind.ACCRUAL).interest
        # current portion: principal of the active schedule due in the 12 months after 31 Mar 2027
        due = LoanScheduleLine.objects.filter(
            version__loan=loan, version__active=True, due__gt=END, due__lte=horizon(END)
        ).aggregate(t=Sum("principal"))["t"]
    assert roll.interest_paid == paid
    # payments' interest + the 31 Mar accrual (its reversal is dated 1 Apr, after the period)
    assert roll.interest_charged == paid + accrued
    assert roll.current == due and roll.long_term == roll.closing - due
    assert roll.split == "schedule" and roll.long_term > 0


def test_periods_chain_opening_is_the_previous_closing() -> None:
    org = load_fixture()
    first = _only(continuity(org, START, dt.date(2027, 1, 31)))
    second = _only(continuity(org, dt.date(2027, 2, 1), END))
    assert second.opening == first.closing
    assert first.closing + second.additions - second.repaid == second.closing == D("32976.83")


def test_tax_book_reads_its_own_lines() -> None:
    org = load_fixture()
    with org_context(org):
        loan = Loan.objects.get()
        retained = Account.objects.filter(subtype="retained_earnings").order_by("code").first()
        assert retained is not None
        post_journal(
            JournalSpec(
                date=dt.date(2027, 3, 31),
                journal_type=JournalCategory.TAX_ADJUSTMENT,
                narration="Tax-only difference on the loan",
                lines=[
                    LineSpec(retained, debit=D("100.00"), book=Book.TAX),
                    LineSpec(loan.loan_account, credit=D("100.00"), book=Book.TAX),
                ],
            ),
            user=None,
        )
    accounting = continuity(org, START, END, "accounting")
    tax = continuity(org, START, END, "tax")
    assert _only(accounting).closing == D("32976.83") == accounting.gl["borrowed"]
    assert _only(tax).closing == D("33076.83") == tax.gl["borrowed"]
    assert tax.difference("borrowed") == accounting.difference("borrowed") == D("0.00")
    assert _only(tax).schedule is None  # the schedule check is an accounting-book check


def test_line_of_credit_and_shareholder_loan_are_current_and_late_loans_excluded() -> None:
    org = chart_org()
    loc = car_loan(
        org,
        reference="LOC-1",
        type=LoanType.LINE_OF_CREDIT,
        is_revolving=True,
        daily_balance_basis=True,
        compounding="daily",
        payment_type="interest_only",
        principal=D("25000.00"),
        nominal_annual_rate=D("8.70"),
        term_months=None,
        first_payment_date=None,
        disbursement_date=None,
    )
    record_draw(loc, D("12400.00"), dt.date(2026, 11, 3))
    record_repayment(loc, D("2400.00"), dt.date(2026, 11, 20))
    later = car_loan(
        org,
        reference="LATE-1",
        disbursement_date=dt.date(2027, 6, 1),
        first_payment_date=dt.date(2027, 7, 1),
    )
    holder = car_loan(
        org,
        reference="SH-1",
        type=LoanType.SHAREHOLDER,
        disbursement_date=dt.date(2026, 12, 1),
        first_payment_date=dt.date(2027, 12, 1),
        term_months=36,
        principal=D("50000.00"),
        nominal_annual_rate=D("0"),
    )
    disburse(holder, not_duplicate=True)
    with org_context(org):
        Loan.objects.filter(pk__in=[loc.pk, later.pk, holder.pk]).update(status=LoanStatus.ACTIVE)
    result = continuity(org, START, END)
    # the loan starting 1 Jun 2027 is left out
    roll, shareholder = sorted(result.borrowed, key=lambda r: r.loan.pk)
    assert shareholder.loan.pk == holder.pk and shareholder.closing == D("50000.00")
    assert shareholder.current == D("50000.00") and shareholder.split == "current_account"
    assert roll.loan.pk == loc.pk
    assert roll.additions == D("12400.00") and roll.repaid == D("2400.00")
    assert roll.closing == D("10000.00")
    assert roll.current == D("10000.00") and roll.long_term == D("0.00")
    assert roll.split == "revolving" and roll.schedule == D("10000.00")
    assert result.difference("borrowed") == D("0.00")


def test_report_date_before_the_loan_start_shows_nothing() -> None:
    org = load_fixture()
    result = continuity(org, dt.date(2026, 1, 1), dt.date(2026, 10, 31))
    assert result.rolls == [] and result.gl == {"borrowed": D("0.00"), "lent": D("0.00")}
