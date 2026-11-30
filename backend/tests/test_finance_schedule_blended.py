"""FN-02-T06 — blended (annuity) generator: payment rounded half-up to the cent, interest per line
half-up, the last payment absorbs the residual so the closing balance is 0.00, 0 % = principal ÷ n.
Checked line by line against the reference fixtures (car loan: 692.88 × 59 + 692.64)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
import yaml
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.finance.schedule import (
    LoanTerms,
    PaymentFrequency,
    Schedule,
    WeekendCalendar,
    blended_payment,
    blended_schedule,
    interest_for,
    periodic_rate,
)
from tests import loan_reference_calculators as ref

day = dt.date.fromisoformat
FULL = [
    "car_loan",
    "equipment_quarterly",
    "mortgage_semi_annual",
    "interest_free",
    "semi_monthly",
    "usd_loan",
]
# Blended fixtures with an event: lines before the event come from the plain generator.
PREFIX = {"rate_change": 12, "early_repayment": 11}


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((ref.FIXTURES / f"{name}.yaml").read_text("utf-8"))
    return data


def terms_of(data: dict[str, Any]) -> LoanTerms:
    t = data["terms"]
    return LoanTerms(
        principal=Decimal(t["principal"]),
        nominal_rate=Decimal(t["nominal_rate"]),
        payments=t["payments"],
        first_payment_date=day(t["first_payment_date"]),
        compounding=t["compounding"],
        payment_frequency=t["payment_frequency"],
        payment_type=t["payment_type"],
        balloon=Decimal(t["balloon"]),
        disbursement_date=day(t["disbursement_date"]),
        business_day_roll=t["business_day_roll"],
        currency=t["currency"],
        calendar=WeekendCalendar.with_holidays(day(h) for h in t.get("holidays", [])),
    )


def as_rows(schedule: Schedule) -> list[dict[str, str | int]]:
    rows: list[dict[str, str | int]] = []
    for line in schedule.lines:
        row: dict[str, str | int] = {"n": line.n, "date": line.date.isoformat()}
        if line.due != line.date:
            row["due"] = line.due.isoformat()
        for name in ("opening", "payment", "interest", "principal", "closing"):
            row[name] = str(getattr(line, name))
        row["cumulative_interest"] = str(line.cumulative_interest)
        rows.append(row)
    return rows


def test_car_loan() -> None:
    schedule = blended_schedule(terms_of(load("car_loan")))
    payments = [line.payment for line in schedule.lines]
    assert schedule.payment == Decimal("692.88")
    assert payments == [Decimal("692.88")] * 59 + [Decimal("692.64")]
    assert schedule.lines[-1].closing == Decimal("0.00")
    assert schedule.lines[0].interest == Decimal("203.88")  # 203.875 exactly: half-up
    assert schedule.total_interest == Decimal("6572.56")
    assert schedule.total_paid == Decimal("41572.56")
    assert schedule.payoff_date == dt.date(2031, 11, 1)
    assert schedule.periodic_rate == Decimal("0.005825")


@pytest.mark.parametrize("name", FULL)
def test_matches_fixture_line_by_line(name: str) -> None:
    data = load(name)
    schedule = blended_schedule(terms_of(data))
    expected = data["expected"]
    assert [str(schedule.payment)] == expected["payments"]
    assert as_rows(schedule) == data["lines"]
    assert schedule.count == expected["count"]
    assert str(schedule.final_payment) == expected["final_payment"]
    assert str(schedule.total_interest) == expected["total_interest"]
    assert str(schedule.total_paid) == expected["total_paid"]
    assert schedule.payoff_date.isoformat() == expected["payoff_date"]
    assert schedule.lines[-1].closing == 0


@pytest.mark.parametrize(("name", "before_event"), PREFIX.items())
def test_lines_before_an_event_match(name: str, before_event: int) -> None:
    data = load(name)
    schedule = blended_schedule(terms_of(data))
    assert str(schedule.payment) == data["expected"]["payments"][0]
    assert as_rows(schedule)[:before_event] == data["lines"][:before_event]
    assert schedule.lines[-1].closing == 0


def test_interest_free_is_principal_over_n() -> None:
    schedule = blended_schedule(terms_of(load("interest_free")))
    assert schedule.payment == Decimal("277.78")  # 10,000 ÷ 36
    assert schedule.final_payment == Decimal("277.70")
    assert schedule.total_interest == 0
    assert blended_payment(Decimal("10000.00"), Decimal(0), 36) == Decimal("277.78")


def test_very_long_term() -> None:
    schedule = blended_schedule(terms_of(load("mortgage_semi_annual")))
    assert schedule.count == 360 and schedule.payment == Decimal("2345.48")


def test_payment_formula() -> None:
    rate = periodic_rate("0.0699", "monthly", "monthly")
    assert blended_payment(Decimal("35000.00"), rate, 60) == Decimal("692.88")
    assert blended_payment(Decimal("1000.00"), Decimal("0.01"), 1) == Decimal("1010.00")
    assert blended_payment(Decimal("0.05"), Decimal(0), 10) == Decimal("0.01")  # 0.005 half-up


def test_single_payment_and_tiny_loans() -> None:
    one = blended_schedule(LoanTerms(Decimal("1000.00"), Decimal("0.12"), 1, dt.date(2027, 1, 31)))
    assert [(ln.payment, ln.interest, ln.closing) for ln in one.lines] == [
        (Decimal("1010.00"), Decimal("10.00"), Decimal("0.00"))
    ]
    with pytest.raises(ValueError, match="too small"):
        blended_schedule(LoanTerms(Decimal("0.01"), Decimal("0"), 12, dt.date(2027, 1, 31)))


def test_balloon_and_other_types_are_not_blended() -> None:
    with pytest.raises(NotImplementedError, match="FN-02-T07"):
        blended_schedule(terms_of(load("balloon")))
    with pytest.raises(ValueError, match="not a blended loan"):
        blended_schedule(terms_of(load("fixed_principal")))


def test_terms_are_validated_plainly() -> None:
    start = dt.date(2027, 1, 1)
    with pytest.raises(ValueError, match="above zero"):
        LoanTerms(Decimal("0.00"), Decimal("0.05"), 12, start)
    with pytest.raises(ValueError, match="in cents"):
        LoanTerms(Decimal("100.001"), Decimal("0.05"), 12, start)
    with pytest.raises(ValueError, match="at least one payment"):
        LoanTerms(Decimal("100.00"), Decimal("0.05"), 0, start)
    with pytest.raises(ValueError, match="can't be negative"):
        LoanTerms(Decimal("100.00"), Decimal("-0.05"), 12, start)
    with pytest.raises(ValueError, match="less than the loan amount"):
        LoanTerms(Decimal("100.00"), Decimal("0.05"), 12, start, balloon=Decimal("100.00"))
    with pytest.raises(ValueError, match="can't be before"):
        LoanTerms(
            Decimal("100.00"), Decimal("0.05"), 12, start, disbursement_date=dt.date(2027, 2, 1)
        )
    with pytest.raises(TypeError, match="not a float"):
        LoanTerms(100.0, Decimal("0.05"), 12, start)  # type: ignore[arg-type]
    terms = LoanTerms("500", "0.05", 12, start, "semi_annual", "bi_weekly")  # type: ignore[arg-type]
    assert terms.principal == Decimal("500.00")
    assert terms.payment_frequency is PaymentFrequency.BI_WEEKLY


@settings(max_examples=300, deadline=None)
@given(
    principal=st.decimals(min_value=Decimal("100.00"), max_value=Decimal("5000000.00"), places=2),
    rate=st.decimals(min_value=Decimal("0"), max_value=Decimal("0.30"), places=4),
    payments=st.integers(min_value=1, max_value=360),
    compounding=st.sampled_from(["monthly", "semi_annual", "annual", "daily", "simple"]),
    frequency=st.sampled_from([f.value for f in PaymentFrequency]),
)
def test_properties(
    principal: Decimal, rate: Decimal, payments: int, compounding: str, frequency: str
) -> None:
    """Closing is 0.00; the line identities hold; Σ principal = loan; only the last payment
    differs from the level payment, by the rounding residual; and the reference calculator A
    gives the same payment."""
    first = dt.date(2027, 1, 15)
    terms = LoanTerms(principal, rate, payments, first, compounding, frequency)  # type: ignore[arg-type]
    rate_i = periodic_rate(rate, compounding, frequency)
    if blended_payment(principal, rate_i, payments) <= interest_for(principal, rate_i):
        # rounded to the cent the payment would not even cover the interest: refused, not run
        with pytest.raises(ValueError, match="doesn't cover"):
            blended_schedule(terms)
        return
    schedule = blended_schedule(terms)
    lines = schedule.lines
    assert lines[-1].closing == 0
    assert sum(ln.principal for ln in lines) == principal
    for previous, line in zip((None, *lines), lines, strict=False):
        assert line.closing == line.opening - line.principal
        assert line.payment == line.interest + line.principal
        assert line.principal > 0 and line.interest >= 0
        if previous is not None:
            assert line.opening == previous.closing
    assert all(ln.payment == schedule.payment for ln in lines[:-1])
    # the residual is at most a cent of rounding per period, grown by interest
    growth = (1 + schedule.periodic_rate) ** payments
    assert abs(lines[-1].payment - schedule.payment) <= Decimal("0.01") * payments * growth
    spec = ref.Spec(
        id="h",
        title="",
        currency="CAD",
        principal=str(principal),
        nominal_rate=str(rate),
        compounding=compounding,
        payment_frequency=frequency,
        payments=payments,
        disbursement_date=first,
        first_payment_date=first,
        payment_type="blended",
    )
    reference = ref.calculate_a(spec)
    assert reference.payments == [schedule.payment]
    assert [ln.closing for ln in reference.lines] == [ln.closing for ln in lines]
