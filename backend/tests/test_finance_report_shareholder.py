"""FN-05-T07 — shareholder loan report (balances, movements, interest).

Acceptance: fixture correct. An amount due to a shareholder (50,000.00 lent to the company on
1 Dec 2026) and an interest-free amount due from a shareholder (10,000.00 since 1 Jun 2025): only
the shareholder loans are listed, each with its continuity figures, its movements (journal number,
increase / decrease, a running balance ending on the closing) and the review notes (carried over
the year end, no interest); a car loan of the same organisation is not in the report.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.finance.disbursement import disburse
from numo9.finance.models import Loan, LoanDirection, LoanType
from numo9.finance.reports.shareholder import shareholder_report
from numo9.finance.status import activate
from tests.finance_helpers import car_loan, chart_org

pytestmark = pytest.mark.django_db
D = Decimal


def _started(loan: Loan) -> None:
    disburse(loan, not_duplicate=True)
    loan.refresh_from_db()
    activate(loan)


def test_shareholder_loans_with_movements_and_notes() -> None:
    org = chart_org()
    due_to = car_loan(
        org,
        reference="SH-TO",
        type=LoanType.SHAREHOLDER,
        principal=D("50000.00"),
        nominal_annual_rate=D("0"),
        term_months=36,
        disbursement_date=dt.date(2026, 12, 1),
        first_payment_date=dt.date(2027, 12, 1),
    )
    due_from = car_loan(
        org,
        reference="SH-FROM",
        type=LoanType.SHAREHOLDER,
        direction=LoanDirection.LENT,
        principal=D("10000.00"),
        nominal_annual_rate=D("0"),
        term_months=36,
        disbursement_date=dt.date(2025, 6, 1),
        first_payment_date=dt.date(2027, 6, 1),
    )
    other = car_loan(org)
    for loan in (due_to, due_from, other):
        _started(loan)
    report = shareholder_report(org, dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    by_ref = {item.roll.loan.reference: item for item in report.loans}
    assert set(by_ref) == {"SH-TO", "SH-FROM"}

    to = by_ref["SH-TO"]
    assert (to.roll.opening, to.roll.additions, to.roll.closing) == (
        D("0.00"),
        D("50000.00"),
        D("50000.00"),
    )
    (movement,) = to.movements
    assert movement.date == dt.date(2026, 12, 1) and movement.journal is not None
    assert (movement.increase, movement.decrease, movement.balance) == (
        D("50000.00"),
        D("0.00"),
        D("50000.00"),
    )
    assert to.notes == []

    owed = by_ref["SH-FROM"]
    assert owed.roll.opening == owed.roll.closing == D("10000.00") and owed.movements == []
    assert [note["code"] for note in owed.notes] == ["carried_over_year_end", "no_interest"]
    assert "10000.00" in owed.notes[0]["message"]
    assert report.as_dict()["loans"][0]["notes"] is not None
