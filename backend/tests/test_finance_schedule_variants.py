"""FN-02-T07 — fixed-principal, interest-only and balloon generators (plus the lender's custom
payment), checked line by line against the reference fixtures and by properties against the
independent reference calculator A."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.finance.schedule import (
    Compounding,
    LoanTerms,
    PaymentFrequency,
    PaymentType,
    blended_payment,
    blended_schedule,
    fixed_principal_schedule,
    generate_schedule,
    interest_only_schedule,
    periodic_rate,
    principal_instalment,
)
from tests import loan_reference_calculators as ref
from tests.loan_schedule_helpers import as_rows, load, terms_of

D = Decimal
START = dt.date(2027, 1, 1)


@pytest.mark.parametrize("name", ["fixed_principal", "interest_only", "balloon"])
def test_matches_fixture_line_by_line(name: str) -> None:
    data = load(name)
    schedule = generate_schedule(terms_of(data))
    expected = data["expected"]
    assert as_rows(schedule.lines) == data["lines"]
    assert schedule.count == expected["count"]
    assert str(schedule.final_payment) == expected["final_payment"]
    assert str(schedule.total_interest) == expected["total_interest"]
    assert str(schedule.total_paid) == expected["total_paid"]
    assert schedule.payoff_date.isoformat() == expected["payoff_date"]
    assert [str(schedule.periodic_rate)] == expected["periodic_rates"]
    assert schedule.lines[-1].closing == 0


def test_fixed_principal() -> None:
    schedule = fixed_principal_schedule(terms_of(load("fixed_principal")))
    principals = [line.principal for line in schedule.lines]
    assert principals == [D("2083.33")] * 23 + [D("2083.41")]  # 50,000 ÷ 24; last takes 0.08
    payments = [line.payment for line in schedule.lines]
    assert payments == sorted(payments, reverse=True)  # the payment falls with the interest
    assert schedule.payment == D("2395.83")  # headline = first payment
    assert principal_instalment(D("50000.00"), 24) == D("2083.33")


def test_interest_only() -> None:
    schedule = interest_only_schedule(terms_of(load("interest_only")))
    assert {line.payment for line in schedule.lines[:-1]} == {D("595.83")}
    assert {line.principal for line in schedule.lines[:-1]} == {D("0.00")}
    assert schedule.final_payment == D("100595.83")
    assert schedule.payment == D("595.83")


def test_balloon() -> None:
    schedule = blended_schedule(terms_of(load("balloon")))
    assert schedule.payment == D("1056.58")
    assert schedule.lines[-2].closing > D("20000.00")  # the balloon is still owed before the end
    assert schedule.final_payment == D("21056.63")
    rate = periodic_rate("0.0649", "monthly", "monthly")
    assert blended_payment(D("60000.00"), rate, 48, D("20000.00")) == D("1056.58")
    assert blended_payment(D("12000.00"), D(0), 10, D("2000.00")) == D("1000.00")  # 0 %


def test_fixed_principal_with_balloon_and_zero_rate() -> None:
    terms = LoanTerms(
        D("10000.00"),
        D("0"),
        4,
        START,
        payment_type=PaymentType.FIXED_PRINCIPAL,
        balloon=D("2000.00"),
    )
    lines = generate_schedule(terms).lines
    assert [ln.payment for ln in lines] == [D("2000.00")] * 3 + [D("4000.00")]
    assert lines[-1].closing == 0


def test_custom_payment_and_negative_amortisation() -> None:
    custom = LoanTerms(
        D("10000.00"),
        D("0.12"),
        12,
        START,
        payment_type=PaymentType.CUSTOM,
        payment_amount=D("900.00"),
    )
    schedule = generate_schedule(custom)
    assert schedule.payment == D("900.00")
    assert {ln.payment for ln in schedule.lines[:-1]} == {D("900.00")}
    assert schedule.lines[-1].closing == 0
    assert not any(ln.negative_amortisation for ln in schedule.lines)
    # 50.00 a month against 100.00 of interest: the balance grows and every line is flagged
    short = LoanTerms(
        D("10000.00"),
        D("0.12"),
        3,
        START,
        payment_type=PaymentType.CUSTOM,
        payment_amount=D("50.00"),
    )
    lines = generate_schedule(short).lines
    assert [ln.negative_amortisation for ln in lines] == [True, True, False]
    assert lines[0].closing == D("10050.00")
    assert lines[-1].closing == 0


def test_an_overpaying_payment_pays_off_early() -> None:
    custom = LoanTerms(
        D("1000.00"), D("0"), 12, START, payment_type=PaymentType.CUSTOM, payment_amount=D("600.00")
    )
    lines = generate_schedule(custom).lines
    assert [(ln.payment, ln.closing) for ln in lines] == [
        (D("600.00"), D("400.00")),
        (D("400.00"), D("0.00")),
    ]


def test_terms_refused_plainly() -> None:
    with pytest.raises(ValueError, match="no separate balloon"):
        LoanTerms(
            D("100.00"),
            D("0.05"),
            12,
            START,
            payment_type=PaymentType.INTEREST_ONLY,
            balloon=D("10.00"),
        )
    with pytest.raises(ValueError, match="payment amount"):
        LoanTerms(D("100.00"), D("0.05"), 12, START, payment_type=PaymentType.CUSTOM)
    with pytest.raises(ValueError, match="not a fixed-principal"):
        fixed_principal_schedule(terms_of(load("car_loan")))
    with pytest.raises(ValueError, match="not an interest-only"):
        interest_only_schedule(terms_of(load("car_loan")))


@settings(max_examples=200, deadline=None)
@given(
    principal=st.decimals(min_value=D("100.00"), max_value=D("2000000.00"), places=2),
    rate=st.decimals(min_value=D("0"), max_value=D("0.25"), places=4),
    payments=st.integers(min_value=1, max_value=360),
    payment_type=st.sampled_from(["fixed_principal", "interest_only", "blended"]),
    balloon_share=st.decimals(min_value=D("0"), max_value=D("0.6"), places=2),
    frequency=st.sampled_from(["monthly", "quarterly", "bi_weekly", "semi_monthly"]),
)
def test_matches_reference_calculator_a(
    principal: Decimal,
    rate: Decimal,
    payments: int,
    payment_type: str,
    balloon_share: Decimal,
    frequency: str,
) -> None:
    """Every variant agrees with calculator A line by line; Σ principal = loan; closing 0.00."""
    balloon = D("0.00")
    if payment_type != PaymentType.INTEREST_ONLY:
        balloon = (principal * balloon_share).quantize(D("0.01"))
    first = dt.date(2027, 1, 15)
    terms = LoanTerms(
        principal,
        rate,
        payments,
        first,
        Compounding.MONTHLY,
        PaymentFrequency(frequency),
        PaymentType(payment_type),
        balloon,
    )
    try:
        schedule = generate_schedule(terms)
    except ValueError as refused:
        assert "doesn't cover" in str(refused)
        return
    spec = ref.Spec(
        id="h",
        title="",
        currency="CAD",
        principal=str(principal),
        nominal_rate=str(rate),
        compounding="monthly",
        payment_frequency=frequency,
        payments=payments,
        disbursement_date=first,
        first_payment_date=first,
        payment_type=payment_type,
        balloon=str(balloon),
    )
    reference = ref.calculate_a(spec)
    assert [(ln.payment, ln.interest, ln.closing) for ln in reference.lines] == [
        (ln.payment, ln.interest, ln.closing) for ln in schedule.lines
    ]
    assert sum(ln.principal for ln in schedule.lines) == principal
    assert schedule.lines[-1].closing == 0
