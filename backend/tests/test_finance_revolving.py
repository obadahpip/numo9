"""FN-01-T09 — revolving line of credit: draws and repayments as loan events, daily-balance flag.

Acceptance: a draw increases the liability, a repayment decreases it (posted once each, Dr bank /
Cr LOC and back); the limit and the balance owed bound them; a revolving loan is never disbursed
as a whole; the daily-balance flag requires daily or simple compounding and revolving lines are
not amortised (FN-01-T05 rules); events are isolated by organisation.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.finance.balances import outstanding
from numo9.finance.disbursement import DisbursementRefused, disburse
from numo9.finance.models import Loan, LoanEvent, LoanType
from numo9.finance.revolving import balance_on, record_draw, record_repayment
from numo9.finance.validation import LoanInvalid, errors_of, validate_loan
from numo9.ledger.models import JournalLine
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import SWEEP_FACTORIES
from tests.finance_helpers import car_loan, chart_org
from tests.item_helpers import rls_flags

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def line_of_credit(org: Organisation, **fields: Any) -> Loan:
    values: dict[str, Any] = {
        "type": LoanType.LINE_OF_CREDIT,
        "is_revolving": True,
        "daily_balance_basis": True,
        "compounding": "daily",
        "payment_type": "interest_only",
        "principal": Decimal("25000.00"),
        "nominal_annual_rate": Decimal("8.70"),
        "term_months": None,
        "first_payment_date": None,
        "disbursement_date": None,
        **fields,
    }
    return car_loan(org, **values)


def test_draw_increases_and_repayment_decreases_the_liability(org: Organisation) -> None:
    loc = line_of_credit(org)
    assert outstanding(loc) == Decimal("0.00")
    draw = record_draw(loc, Decimal("12400"), dt.date(2026, 11, 3))
    assert outstanding(loc) == Decimal("12400.00")
    repaid = record_repayment(loc, Decimal("2400.00"), dt.date(2026, 11, 20))
    assert outstanding(loc) == Decimal("10000.00")
    with org_context(org):
        draw_lines = list(
            JournalLine.objects.filter(entry=draw.entry)
            .order_by("line_no")
            .values_list("account__code", "debit", "credit")
        )
        repay_lines = list(
            JournalLine.objects.filter(entry=repaid.entry)
            .order_by("line_no")
            .values_list("account__code", "debit", "credit")
        )
    code = loc.loan_account.code
    assert draw_lines == [
        ("1010", Decimal("12400.00"), Decimal("0")),
        (code, Decimal("0"), Decimal("12400.00")),
    ]
    assert repay_lines == [
        (code, Decimal("2400.00"), Decimal("0")),
        ("1010", Decimal("0"), Decimal("2400.00")),
    ]
    assert balance_on(loc, dt.date(2026, 11, 2)) == Decimal("0.00")
    assert balance_on(loc, dt.date(2026, 11, 19)) == Decimal("12400.00")
    assert balance_on(loc) == Decimal("10000.00")
    assert (draw.signed_amount, repaid.signed_amount) == (Decimal("12400.00"), Decimal("-2400.00"))


def test_limit_and_balance_bound_the_events(org: Organisation) -> None:
    loc = line_of_credit(org)
    record_draw(loc, Decimal("20000"), dt.date(2026, 11, 3))
    with pytest.raises(DisbursementRefused) as caught:
        record_draw(loc, Decimal("5000.01"), dt.date(2026, 11, 4))
    assert caught.value.code == "finance.loan.over_limit"
    assert "You can draw up to 5,000.00" in caught.value.messages[0]
    with pytest.raises(DisbursementRefused) as caught:
        record_repayment(loc, Decimal("20000.01"), dt.date(2026, 11, 5))
    assert caught.value.code == "finance.loan.over_repaid"


def test_revolving_lines_are_not_disbursed_and_term_loans_have_no_draws(org: Organisation) -> None:
    loc = line_of_credit(org)
    with pytest.raises(DisbursementRefused) as caught:
        disburse(loc, not_duplicate=True)
    assert caught.value.code == "finance.loan.revolving"
    car = car_loan(org)
    with pytest.raises(DisbursementRefused) as caught:
        record_draw(car, Decimal("100"), dt.date(2026, 11, 3))
    assert caught.value.code == "finance.loan.not_revolving"


def test_validation_of_the_revolving_and_daily_flags(org: Organisation) -> None:
    loc = line_of_credit(org)
    with org_context(org):
        validate_loan(loc)
        loc.payment_type = "blended"
        loc.compounding = "monthly"
        with pytest.raises(LoanInvalid) as caught:
            validate_loan(loc)
    assert errors_of(caught.value) == {
        "compounding": ["finance.loan.daily_basis_compounding"],
        "payment_type": ["finance.loan.revolving_payment_type"],
    }


def test_events_are_isolated(org: Organisation) -> None:
    assert rls_flags("finance_loanevent") == (True, True)
    row = SWEEP_FACTORIES["finance.LoanEvent"](org)
    assert isinstance(row, LoanEvent) and row.organisation_id == org.pk
