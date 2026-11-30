"""Schedule generators by payment type (FN-02-T06, FN-02-T07).

One loop makes the lines of every periodic loan; what differs between the payment types is the
**payment of a regular line** (ADR-0010 §2):

- ``blended`` — a level payment ``(P − B·v^n)·i / (1 − v^n)`` with ``v = 1/(1+i)``
  (``(P − B)/n`` at 0 %), half-up to the cent once; ``B`` is the balloon (0 without one);
- ``fixed_principal`` — the same principal ``(P − B)/n`` (half-up) every period plus the
  period's interest, so the payment falls over time;
- ``interest_only`` — the period's interest only; the whole principal is paid with the last
  payment (an interest-only loan has no separate balloon);
- ``custom`` — the lender's stated payment (``LoanTerms.payment_amount``); a payment below the
  interest due grows the balance (negative amortisation, ``ScheduleLine.negative_amortisation``).

Each line: ``interest = opening × i`` half-up to the cent (a daily-basis loan: actual/365 on the
balance from the previous actual payment date, ``daily.days_interest``);
``principal = payment − interest``; ``closing = opening − principal``. The **last payment** is
``opening + interest`` — it absorbs the rounding residual and the balloon, so the closing balance
is exactly 0.00. A line whose payment would be more than what is owed pays the loan off there (the
schedule ends early).
"""

from __future__ import annotations

from decimal import Decimal, localcontext

from numo9.finance.schedule.daily import ONE_DAY, RateTimeline, days_interest
from numo9.finance.schedule.dates import payment_dates
from numo9.finance.schedule.rates import periodic_rate
from numo9.finance.schedule.terms import (
    WORK_CONTEXT,
    ZERO,
    LoanTerms,
    PaymentType,
    Schedule,
    ScheduleLine,
    interest_for,
    round_cent,
)


def blended_payment(
    principal: Decimal, rate: Decimal, payments: int, balloon: Decimal = ZERO
) -> Decimal:
    """The level payment that repays ``principal`` in ``payments`` periods at periodic ``rate``
    leaving ``balloon`` to pay with the last one, half-up to the cent
    (``(principal − balloon) / payments`` at 0 %)."""
    if payments < 1:
        raise ValueError("A loan needs at least one payment.")
    with localcontext(WORK_CONTEXT):
        if rate == 0:
            return round_cent((principal - balloon) / payments)
        discount = (1 + rate) ** -payments
        return round_cent((principal - balloon * discount) * rate / (1 - discount))


def principal_instalment(principal: Decimal, payments: int, balloon: Decimal = ZERO) -> Decimal:
    """The principal repaid each period by a fixed-principal loan: ``(P − B)/n`` half-up."""
    if payments < 1:
        raise ValueError("A loan needs at least one payment.")
    with localcontext(WORK_CONTEXT):
        return round_cent((principal - balloon) / payments)


def regular_payment(terms: LoanTerms, balance: Decimal, rate: Decimal, remaining: int) -> Decimal:
    """What a regular line pays before its interest is known: the level payment (blended,
    custom), the principal instalment (fixed principal) or 0 (interest-only)."""
    if terms.payment_type is PaymentType.BLENDED:
        return blended_payment(balance, rate, remaining, terms.balloon)
    if terms.payment_type is PaymentType.CUSTOM:
        if terms.payment_amount is None:  # LoanTerms refuses this; kept for the type checker
            raise ValueError("A custom payment loan needs the lender's payment amount.")
        return terms.payment_amount
    if terms.payment_type is PaymentType.FIXED_PRINCIPAL:
        return principal_instalment(balance, remaining, terms.balloon)
    return ZERO


def line_payment(terms: LoanTerms, regular: Decimal, interest: Decimal) -> Decimal:
    """The scheduled payment of a regular (not last) line."""
    if terms.payment_type is PaymentType.FIXED_PRINCIPAL:
        return regular + interest
    if terms.payment_type is PaymentType.INTEREST_ONLY:
        return interest
    return regular


def generate_schedule(terms: LoanTerms) -> Schedule:
    """Every line of a periodic loan of any payment type (see the module docstring)."""
    rate = periodic_rate(terms.nominal_rate, terms.compounding, terms.payment_frequency)
    regular = regular_payment(terms, terms.principal, rate, terms.payments)
    if terms.payment_type is PaymentType.BLENDED and regular <= interest_for(terms.principal, rate):
        raise ValueError(
            f"A payment of {regular} doesn't cover the first period's interest; "
            "the loan amount is too small for this many payments."
        )
    dates = payment_dates(
        terms.first_payment_date,
        terms.payment_frequency,
        terms.payments,
        business_day_roll=terms.business_day_roll,
        calendar=terms.calendar,
    )
    lines: list[ScheduleLine] = []
    balance = terms.principal
    cumulative = ZERO
    timeline = RateTimeline(terms.nominal_rate)
    previous = terms.disbursement_date
    for when in dates:
        if terms.daily_basis and previous is not None:
            # actual/365 from the previous payment (or disbursement) date to the actual date
            interest = days_interest(balance, previous, when.date - ONE_DAY, timeline)
            previous = when.date
        else:
            interest = interest_for(balance, rate)
        due = balance + interest
        paid = line_payment(terms, regular, interest)
        if when.n == terms.payments or due <= paid:
            paid = due
        principal = paid - interest
        cumulative += interest
        lines.append(
            ScheduleLine(
                n=when.n,
                due=when.due,
                date=when.date,
                opening=balance,
                payment=paid,
                interest=interest,
                principal=principal,
                closing=balance - principal,
                cumulative_interest=cumulative,
            )
        )
        balance -= principal
        if balance == ZERO:
            break
    headline = regular if terms.payment_type in _LEVEL else lines[0].payment
    return Schedule(terms=terms, periodic_rate=rate, payment=headline, lines=tuple(lines))


#: Payment types whose regular payment is level (the headline payment of the schedule); the
#: others' headline is their first payment.
_LEVEL = frozenset({PaymentType.BLENDED, PaymentType.CUSTOM})


def fixed_principal_schedule(terms: LoanTerms) -> Schedule:
    """Every line of a fixed-principal loan: ``(P − B)/n`` principal plus the period's interest."""
    if terms.payment_type is not PaymentType.FIXED_PRINCIPAL:
        raise ValueError(f"A {terms.payment_type.value} loan is not a fixed-principal loan.")
    return generate_schedule(terms)


def interest_only_schedule(terms: LoanTerms) -> Schedule:
    """Every line of an interest-only loan: interest each period, the principal with the last."""
    if terms.payment_type is not PaymentType.INTEREST_ONLY:
        raise ValueError(f"A {terms.payment_type.value} loan is not an interest-only loan.")
    return generate_schedule(terms)
