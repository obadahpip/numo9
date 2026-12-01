"""FN-03-T10 — a line of credit's interest posts from the bank statement; the variance against
Numo9's daily-balance calculation is shown.

Acceptance: on a line of credit (8.70 %, actual/365) drawn 12,400.00 on 3 Nov 2026 and repaid
2,400.00 on 20 Nov, Numo9 calculates (12,400.00 × 17 + 10,000.00 × 11) × 8.70 % / 365 = 76.46 for
3–30 Nov; the statement charges 76.50: the journal posts 76.50 (Dr interest / Cr bank, type
loan_payment, dated 30 Nov), the posting keeps calculated 76.46 and variance +0.04; once per
statement date; the next statement's period starts the day after; a term loan is refused.
"""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import pytest

from numo9.finance.models import Loan, LoanType, PostingKind
from numo9.finance.posting import PostingRefused
from numo9.finance.revolving import record_draw, record_repayment
from numo9.finance.statement_interest import calculated_interest, post_statement_interest
from numo9.finance.status import activate
from numo9.tenancy.models import Organisation
from tests.finance_helpers import car_loan, chart_org
from tests.loan_posting_helpers import active_car_loan, entry_lines

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def line_of_credit(org: Organisation, **fields: Any) -> Loan:
    loc = car_loan(
        org,
        type=LoanType.LINE_OF_CREDIT,
        is_revolving=True,
        daily_balance_basis=True,
        compounding="daily",
        payment_type="interest_only",
        principal=Decimal("25000.00"),
        nominal_annual_rate=Decimal("8.70"),
        term_months=None,
        first_payment_date=None,
        disbursement_date=None,
        **fields,
    )
    activate(loc)
    loc.refresh_from_db()
    record_draw(loc, Decimal("12400.00"), D(2026, 11, 3))
    record_repayment(loc, Decimal("2400.00"), D(2026, 11, 20))
    return loc


def reference(days_by_balance: list[tuple[str, int]]) -> Decimal:
    exact = sum(Decimal(balance) * days for balance, days in days_by_balance) * Decimal("0.087")
    return (exact / 365).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def test_statement_amount_posts_and_the_variance_is_kept(org: Organisation) -> None:
    loc = line_of_credit(org)
    expected = reference([("12400.00", 17), ("10000.00", 11)])
    assert expected == Decimal("76.46")
    assert calculated_interest(loc, D(2026, 11, 3), D(2026, 11, 30)) == expected

    result = post_statement_interest(loc, D(2026, 11, 30), Decimal("76.50"))
    assert result.created
    posting = result.posting
    assert posting.kind == PostingKind.STATEMENT_INTEREST
    assert (posting.period_start, posting.period_end) == (D(2026, 11, 3), D(2026, 11, 30))
    assert posting.interest == Decimal("76.50")  # the books follow the statement
    assert posting.calculated_interest == Decimal("76.46")
    assert posting.variance == Decimal("0.04")
    entry = result.entry
    assert (entry.type, entry.date) == ("loan_payment", D(2026, 11, 30))
    assert entry_lines(entry) == [
        (loc.interest_account.code, Decimal("76.50"), Decimal("0.00")),
        ("1010", Decimal("0.00"), Decimal("76.50")),
    ]
    again = post_statement_interest(loc, D(2026, 11, 30), Decimal("76.50"))
    assert not again.created and again.posting.pk == posting.pk

    december = post_statement_interest(loc, D(2026, 12, 31), Decimal("73.89"))
    assert december.posting.period_start == D(2026, 12, 1)
    assert december.posting.calculated_interest == reference([("10000.00", 31)]) == Decimal("73.89")
    assert december.posting.variance == Decimal("0.00")


def test_refusals(org: Organisation) -> None:
    loan = active_car_loan(org)
    with pytest.raises(PostingRefused) as caught:
        post_statement_interest(loan, D(2026, 12, 31), Decimal("10.00"))
    assert caught.value.code == "finance.posting.not_revolving"
    loc = line_of_credit(org, reference="LOC-1")
    with pytest.raises(PostingRefused) as caught:
        post_statement_interest(loc, D(2026, 11, 30), Decimal("0"))
    assert caught.value.code == "finance.posting.statement_amount"
