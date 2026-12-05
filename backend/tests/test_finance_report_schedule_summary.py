"""FN-05-T05 — loan schedule summary / 12-month cash requirement.

Acceptance: fixture totals correct. A 0 % loan of 12,000.00 over 12 monthly payments needs
12,000.00 in the next 12 months (12 × 1,000.00, no interest); on the FN-03 fixture at 31 Mar 2027
the next payment is no. 5 on 1 Apr 2027, the 12 months hold payments 5–16 (Apr 2027 … Mar 2028)
and principal + interest = Σ of their payments; the month buckets add up to the loan; a line of
credit has its balance and no schedule; borrowed and lent loans are totalled apart.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.db.models import Count, Sum

from numo9.finance.disbursement import disburse
from numo9.finance.fixtures import load_fixture
from numo9.finance.models import LoanScheduleLine, LoanType
from numo9.finance.reports.schedule_summary import months_after, schedule_summary
from numo9.finance.revolving import record_draw
from numo9.finance.schedules import ensure_schedule
from numo9.finance.status import activate
from numo9.tenancy.context import org_context
from tests.finance_helpers import car_loan, chart_org

pytestmark = pytest.mark.django_db
D = Decimal
AS_OF = dt.date(2027, 3, 31)


def test_fixture_next_twelve_months() -> None:
    org = load_fixture()
    report = schedule_summary(org, AS_OF)
    (summary,) = report.of("borrowed")
    assert summary.balance == D("32976.83")
    assert summary.rate == D("6.9900")
    assert summary.next_date == dt.date(2027, 4, 1)
    with org_context(org):
        lines = LoanScheduleLine.objects.filter(
            version__loan=summary.loan,
            version__active=True,
            date__gt=AS_OF,
            date__lte=dt.date(2028, 3, 31),
        )
        expected = lines.aggregate(
            n=Count("pk"), p=Sum("principal"), i=Sum("interest"), pay=Sum("payment")
        )
        first = lines.order_by("n").first()
    assert first is not None and (first.n, summary.next_payment) == (5, first.payment)
    assert summary.payments == expected["n"] == 12
    assert (summary.principal, summary.interest) == (expected["p"], expected["i"])
    assert summary.cash == expected["pay"]
    assert summary.maturity == dt.date(2031, 11, 1)
    assert len(summary.months) == 12 and min(summary.months) == dt.date(2027, 4, 1)
    assert sum((p + i for p, i in summary.months.values()), D("0")) == summary.cash
    assert report.total("borrowed", "cash") == summary.cash
    assert report.total("lent", "cash") == D("0.00")


def test_zero_rate_loan_and_line_of_credit() -> None:
    org = chart_org()
    loan = car_loan(
        org,
        reference="EQ-0",
        type=LoanType.EQUIPMENT,
        principal=D("12000.00"),
        nominal_annual_rate=D("0"),
        term_months=12,
        disbursement_date=dt.date(2027, 1, 15),
        first_payment_date=dt.date(2027, 2, 1),
    )
    disburse(loan, not_duplicate=True)
    loan.refresh_from_db()
    activate(loan)
    loan.refresh_from_db()
    ensure_schedule(loan)
    loc = car_loan(
        org,
        reference="LOC-1",
        type=LoanType.LINE_OF_CREDIT,
        is_revolving=True,
        daily_balance_basis=True,
        compounding="daily",
        payment_type="interest_only",
        principal=D("25000.00"),
        term_months=None,
        first_payment_date=None,
        disbursement_date=None,
    )
    record_draw(loc, D("4000.00"), dt.date(2027, 1, 20))
    activate(loc)
    report = schedule_summary(org, dt.date(2027, 1, 31))
    by_ref = {s.loan.reference: s for s in report.of("borrowed")}
    equipment, line = by_ref["EQ-0"], by_ref["LOC-1"]
    assert equipment.balance == D("12000.00") and equipment.payments == 12
    assert (equipment.principal, equipment.interest, equipment.cash) == (
        D("12000.00"),
        D("0.00"),
        D("12000.00"),
    )
    assert equipment.next_payment == D("1000.00") and equipment.maturity == dt.date(2028, 1, 1)
    assert line.scheduled is False and line.balance == D("4000.00") and line.cash == D("0.00")
    assert report.total("borrowed", "balance") == D("16000.00")
    assert report.total("borrowed", "cash") == D("12000.00")


def test_months_of_the_window() -> None:
    assert months_after(dt.date(2027, 3, 31))[0] == dt.date(2027, 4, 1)
    assert len(months_after(dt.date(2027, 3, 31))) == 12
    mid = months_after(dt.date(2027, 3, 15))  # 16 Mar 2027 … 15 Mar 2028: 13 calendar months
    assert (mid[0], mid[-1], len(mid)) == (dt.date(2027, 3, 1), dt.date(2028, 3, 1), 13)
