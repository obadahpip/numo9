"""FN-02-T02 — two independent reference calculators for the loan fixtures.

The expected schedules in ``tests/fixtures/finance/loans/*.yaml`` are written by this module, never
by the production engine (``numo9.finance.schedule``), and the module imports nothing from it. Two
calculators work the same conventions out in two different ways:

- **Calculator A — exact rationals.** Every amount is a ``fractions.Fraction``. The periodic rate
  ``(1 + j/m)^(m/p) − 1`` is exact when it is rational (``m = p``, simple interest, a whole power)
  and otherwise taken as the p-th root of the exact rational ``(1 + j/m)^m`` by integer Newton
  iteration to 80 decimal places; then it is rounded to 28 significant digits (half-even, the
  ``decimal`` default context) — the precision the engine holds a rate in. The annuity payment is
  the closed form on that rate, evaluated exactly. Dates come from ``calendar.monthrange``.
- **Calculator B — spreadsheet floats.** IEEE-754 doubles with the ``numpy-financial`` formulas
  re-implemented by hand (``pmt``: ``−(fv + pv·(1+r)^n)·r / ((1+r)^n − 1)``; ``r = 0`` →
  ``−(pv + fv)/n``), each rounded value taken from the float the way a spreadsheet ``ROUND`` does
  (15 significant digits, then half-up). Dates come from ``dateutil.relativedelta``.

``compare(a, b)`` checks that both calculators give the same lines to the cent and reports the
largest gap between their unrounded interest amounts; the result is written into each fixture's
``verification`` block. Regenerate (after changing a convention, with the accountant's sign-off)::

    cd backend && python -m tests.loan_reference_calculators --write

Conventions (FN-02 card, ADR-007 loan engine; written down in every fixture):

- periodic interest of a line = opening balance × periodic rate, rounded half-up to the cent;
  principal = payment − interest; closing = opening − principal;
- blended payment = ``(P − B·v^n)·i / (1 − v^n)`` with ``v = 1/(1+i)`` (``(P − B)/n`` at 0 %),
  rounded half-up to the cent; the last payment is ``opening + interest`` (it absorbs the rounding
  residual and, with a balloon, the balloon) so the closing balance is exactly 0.00;
- fixed principal: principal ``(P − B)/n`` rounded half-up, last line takes the residual;
  interest-only: payment = interest, the last payment adds the whole principal;
- monthly-type dates keep the first payment's day of month, clipped to the month's last day
  (31 Jan → 28/29 Feb → 31 Mar); semi-monthly is the 15th and the last day; with the business-day
  roll on, a payment on a weekend or listed holiday moves to the next business day (the nominal
  date, not the rolled one, anchors the next payment; periodic interest is not changed by a roll);
- rate change on a periodic-basis loan: the new rate applies to the periods that start on or after
  the effective date; the balance then is re-amortised over the remaining payments;
- extra (lump-sum) payment: paid with the scheduled payment, all of it to principal; the regular
  payment stays and the term shortens; a line whose payment would exceed balance + interest pays
  the loan off;
- line of credit (daily basis): interest = Σ end-of-day balance × j / 365 over the days of the
  period (first period from the opening date inclusive, then from the day after the previous
  statement date to the statement date inclusive), rounded half-up once per period and paid on the
  statement date; a draw accrues from its date, a repayment stops accruing on its date.
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from typing import Any

import yaml
from dateutil.relativedelta import relativedelta

FIXTURES = Path(__file__).parent / "fixtures" / "finance" / "loans"

COMPOUNDING_PER_YEAR = {"monthly": 12, "semi_annual": 2, "annual": 1, "daily": 365}
PAYMENTS_PER_YEAR = {
    "weekly": 52,
    "bi_weekly": 26,
    "semi_monthly": 24,
    "monthly": 12,
    "quarterly": 4,
    "annual": 1,
}
MONTHS_BETWEEN = {"monthly": 1, "quarterly": 3, "annual": 12}

# --------------------------------------------------------------------------------------------
# Loan specifications (the inputs of the 12 fixtures)
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RateChange:
    effective_date: dt.date
    nominal_rate: str


@dataclass(frozen=True)
class Extra:
    n: int
    amount: str


@dataclass(frozen=True)
class LocEvent:
    date: dt.date
    kind: str  # "draw" | "repayment"
    amount: str


@dataclass(frozen=True)
class Spec:
    id: str
    title: str
    currency: str
    principal: str
    nominal_rate: str
    compounding: str  # monthly | semi_annual | annual | daily | simple
    payment_frequency: str
    payments: int
    disbursement_date: dt.date
    first_payment_date: dt.date
    payment_type: str  # blended | fixed_principal | interest_only | line_of_credit
    balloon: str = "0.00"
    business_day_roll: bool = False
    holidays: tuple[dt.date, ...] = ()
    rate_changes: tuple[RateChange, ...] = ()
    extras: tuple[Extra, ...] = ()
    loc_events: tuple[LocEvent, ...] = ()
    statement_dates: tuple[dt.date, ...] = ()
    anchor: str = ""
    notes: tuple[str, ...] = field(default_factory=tuple)


def _d(text: str) -> dt.date:
    return dt.date.fromisoformat(text)


# Federal statutory holidays of 2027 as observed (numo9/tax/data/holidays_ca.json); the equipment
# fixture lists them so it does not change when later years are added to the holiday data.
FEDERAL_2027 = tuple(
    _d(x)
    for x in (
        "2027-01-01",
        "2027-03-26",
        "2027-03-29",
        "2027-05-24",
        "2027-07-01",
        "2027-09-06",
        "2027-09-30",
        "2027-10-11",
        "2027-11-11",
        "2027-12-27",
        "2027-12-28",
    )
)

SPECS: tuple[Spec, ...] = (
    Spec(
        id="car_loan",
        title="Vehicle loan 35,000 at 6.99 % for 60 months (plan flow F4)",
        currency="CAD",
        principal="35000.00",
        nominal_rate="0.0699",
        compounding="monthly",
        payment_frequency="monthly",
        payments=60,
        disbursement_date=_d("2026-11-01"),
        first_payment_date=_d("2026-12-01"),
        payment_type="blended",
        anchor="Payment 692.88 as on the lender's letter (Phase 2 plan, flow F4 and FN-02-T02).",
    ),
    Spec(
        id="equipment_quarterly",
        title="Equipment loan, quarterly payments, monthly compounding, month-end dates rolled",
        currency="CAD",
        principal="120000.00",
        nominal_rate="0.0825",
        compounding="monthly",
        payment_frequency="quarterly",
        payments=20,
        disbursement_date=_d("2026-10-31"),
        first_payment_date=_d("2027-01-31"),
        payment_type="blended",
        business_day_roll=True,
        holidays=FEDERAL_2027,
        notes=(
            "31 Jan start: 30 Apr, 31 Jul, 31 Oct, 31 Jan …; weekend dates roll to Monday.",
            "Holidays listed are the 2027 federal ones; later years roll on weekends only.",
        ),
    ),
    Spec(
        id="mortgage_semi_annual",
        title="Canadian mortgage, 4.79 % compounded semi-annually, monthly payments, 30 years",
        currency="CAD",
        principal="450000.00",
        nominal_rate="0.0479",
        compounding="semi_annual",
        payment_frequency="monthly",
        payments=360,
        disbursement_date=_d("2026-12-15"),
        first_payment_date=_d("2027-01-15"),
        payment_type="blended",
        notes=(
            "Interest Act s. 6 practice: rate stated compounded semi-annually, not in advance.",
            "Monthly rate = 1.02395^(1/6) − 1 (irrational): fixture rate exact to 28 digits.",
            "Also the very-long-term case (360 payments).",
        ),
    ),
    Spec(
        id="interest_free",
        title="Interest-free shareholder loan 10,000 over 36 months (0 %)",
        currency="CAD",
        principal="10000.00",
        nominal_rate="0",
        compounding="monthly",
        payment_frequency="monthly",
        payments=36,
        disbursement_date=_d("2026-12-01"),
        first_payment_date=_d("2027-01-01"),
        payment_type="blended",
        notes=("0 %: payment = principal ÷ n = 277.78; the last payment is 277.70.",),
    ),
    Spec(
        id="balloon",
        title="Vehicle loan 60,000 at 6.49 % for 48 months with a 20,000 balloon",
        currency="CAD",
        principal="60000.00",
        nominal_rate="0.0649",
        compounding="monthly",
        payment_frequency="monthly",
        payments=48,
        disbursement_date=_d("2026-12-15"),
        first_payment_date=_d("2027-01-15"),
        payment_type="blended",
        balloon="20000.00",
        notes=("The balloon is paid with the last payment (last payment = opening + interest).",),
    ),
    Spec(
        id="interest_only",
        title="Interest-only term loan 100,000 at 7.15 % for 12 months, principal at maturity",
        currency="CAD",
        principal="100000.00",
        nominal_rate="0.0715",
        compounding="monthly",
        payment_frequency="monthly",
        payments=12,
        disbursement_date=_d("2026-12-01"),
        first_payment_date=_d("2027-01-01"),
        payment_type="interest_only",
    ),
    Spec(
        id="fixed_principal",
        title="Fixed-principal loan 50,000 at 7.5 % over 24 months",
        currency="CAD",
        principal="50000.00",
        nominal_rate="0.075",
        compounding="monthly",
        payment_frequency="monthly",
        payments=24,
        disbursement_date=_d("2026-12-01"),
        first_payment_date=_d("2027-01-01"),
        payment_type="fixed_principal",
        notes=("Principal 50,000 ÷ 24 = 2,083.33 per payment; the last line takes 2,083.41.",),
    ),
    Spec(
        id="semi_monthly",
        title="Consumer loan 15,000 at 9.9 % compounded monthly, semi-monthly payments",
        currency="CAD",
        principal="15000.00",
        nominal_rate="0.099",
        compounding="monthly",
        payment_frequency="semi_monthly",
        payments=48,
        disbursement_date=_d("2026-12-31"),
        first_payment_date=_d("2027-01-15"),
        payment_type="blended",
        notes=("Payments on the 15th and the last day of each month (28 Feb 2027, 29 Feb 2028).",),
    ),
    Spec(
        id="loc_daily",
        title="Line of credit at 7.45 %, interest on daily balances (actual/365), monthly",
        currency="CAD",
        principal="0.00",
        nominal_rate="0.0745",
        compounding="daily",
        payment_frequency="monthly",
        payments=3,
        disbursement_date=_d("2027-01-04"),
        first_payment_date=_d("2027-01-31"),
        payment_type="line_of_credit",
        loc_events=(
            LocEvent(_d("2027-01-04"), "draw", "20000.00"),
            LocEvent(_d("2027-01-20"), "draw", "5000.00"),
            LocEvent(_d("2027-02-10"), "repayment", "8000.00"),
            LocEvent(_d("2027-02-28"), "draw", "3000.00"),
            LocEvent(_d("2027-03-15"), "repayment", "10000.00"),
        ),
        statement_dates=(_d("2027-01-31"), _d("2027-02-28"), _d("2027-03-31")),
        notes=(
            "Revolving: no term; interest is paid on each statement date, never capitalised.",
            "payment = interest + repayments; principal = repayments − draws (negative: net draw).",
        ),
    ),
    Spec(
        id="usd_loan",
        title="US-dollar equipment loan USD 50,000 at 5.5 % for 36 months",
        currency="USD",
        principal="50000.00",
        nominal_rate="0.055",
        compounding="monthly",
        payment_frequency="monthly",
        payments=36,
        disbursement_date=_d("2027-01-01"),
        first_payment_date=_d("2027-02-01"),
        payment_type="blended",
        notes=("Amounts in USD cents; translation to CAD is R-02's job, not the schedule's.",),
    ),
    Spec(
        id="rate_change",
        title="Variable loan 30,000 over 36 months: 6 % then 7.5 % from payment 13",
        currency="CAD",
        principal="30000.00",
        nominal_rate="0.06",
        compounding="monthly",
        payment_frequency="monthly",
        payments=36,
        disbursement_date=_d("2026-11-01"),
        first_payment_date=_d("2026-12-01"),
        payment_type="blended",
        rate_changes=(RateChange(_d("2027-11-01"), "0.075"),),
        notes=(
            "Periodic basis: 7.5 % applies from the period that starts 1 Nov 2027 (payment 13).",
            "The balance after payment 12 is re-amortised over the 24 remaining payments.",
        ),
    ),
    Spec(
        id="early_repayment",
        title="Loan 25,000 at 5.9 % for 48 months with a 5,000 extra payment with payment 12",
        currency="CAD",
        principal="25000.00",
        nominal_rate="0.059",
        compounding="monthly",
        payment_frequency="monthly",
        payments=48,
        disbursement_date=_d("2026-12-01"),
        first_payment_date=_d("2027-01-01"),
        payment_type="blended",
        extras=(Extra(12, "5000.00"),),
        notes=("The regular payment stays; the term shortens.",),
    ),
)

# --------------------------------------------------------------------------------------------
# Shared result shape
# --------------------------------------------------------------------------------------------


@dataclass
class Line:
    n: int
    due: dt.date
    date: dt.date
    opening: Decimal
    payment: Decimal
    interest: Decimal
    principal: Decimal
    closing: Decimal
    cumulative_interest: Decimal
    extra: Decimal = Decimal("0.00")
    draws: Decimal = Decimal("0.00")
    repayments: Decimal = Decimal("0.00")
    days: int = 0
    unrounded_interest: float = 0.0
    half_cent_tie: bool = False  # the exact interest was exactly half a cent (half-up matters)


@dataclass
class Result:
    periodic_rates: list[Decimal]  # one per rate in force (28 significant digits)
    payments: list[Decimal]  # regular payment per rate period
    lines: list[Line]


CENT = Decimal("0.01")


def _cents(value: Fraction) -> Decimal:
    """Half-up to the cent of an exact rational (positive or negative)."""
    sign = -1 if value < 0 else 1
    hundredths = math.floor(abs(value) * 100 + Fraction(1, 2))
    return Decimal(sign * hundredths) / 100


def _round28(value: Fraction) -> Fraction:
    """28 significant digits, half-even, like the decimal default context."""
    if value == 0:
        return value
    with localcontext() as ctx:
        ctx.prec = 100
        exact = Decimal(value.numerator) / Decimal(value.denominator)
        ctx.prec = 28
        return Fraction(+exact)


# --------------------------------------------------------------------------------------------
# Calculator A — exact rationals
# --------------------------------------------------------------------------------------------


def _nth_root(value: Fraction, n: int, digits: int = 80) -> Fraction:
    """⌊value^(1/n)·10^digits⌋ / 10^digits by integer Newton iteration (value > 0)."""
    scaled = value.numerator * 10 ** (digits * n) // value.denominator
    x = 1 << ((scaled.bit_length() + n - 1) // n)  # an upper bound
    while True:
        y = ((n - 1) * x + scaled // x ** (n - 1)) // n
        if y >= x:
            break
        x = y
    return Fraction(x, 10**digits)


def rate_a(nominal: str, compounding: str, frequency: str) -> Fraction:
    j = Fraction(nominal)
    p = PAYMENTS_PER_YEAR[frequency]
    if compounding == "simple":
        return _round28(j / p)
    m = COMPOUNDING_PER_YEAR[compounding]
    if m == p:
        return _round28(j / m)
    if m % p == 0:
        return _round28((1 + j / m) ** (m // p) - 1)
    return _round28(_nth_root((1 + j / m) ** m, p) - 1)


def _blended_payment_a(balance: Fraction, i: Fraction, n: int, balloon: Fraction) -> Decimal:
    if i == 0:
        return _cents((balance - balloon) / n)
    v_n = 1 / (1 + i) ** n
    return _cents((balance - balloon * v_n) * i / (1 - v_n))


def dates_a(spec: Spec, count: int) -> list[tuple[dt.date, dt.date]]:
    """(nominal, paid) dates with calendar.monthrange arithmetic."""
    first = spec.first_payment_date
    out: list[dt.date] = []
    freq = spec.payment_frequency
    if freq in ("weekly", "bi_weekly"):
        step = 7 if freq == "weekly" else 14
        out = [first + dt.timedelta(days=step * k) for k in range(count)]
    elif freq == "semi_monthly":
        y, m = first.year, first.month
        last = calendar.monthrange(y, m)[1]
        half = 0 if first.day == 15 else 1
        assert first.day in (15, last)
        while len(out) < count:
            last = calendar.monthrange(y, m)[1]
            out.append(dt.date(y, m, 15 if half == 0 else last))
            half ^= 1
            if half == 0:
                y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    else:
        step = MONTHS_BETWEEN[freq]
        for k in range(count):
            months = first.month - 1 + step * k
            y, m = first.year + months // 12, months % 12 + 1
            out.append(dt.date(y, m, min(first.day, calendar.monthrange(y, m)[1])))
    holidays = set(spec.holidays)

    def roll(day: dt.date) -> dt.date:
        while spec.business_day_roll and (day.weekday() >= 5 or day in holidays):
            day += dt.timedelta(days=1)
        return day

    return [(d, roll(d)) for d in out]


def calculate_a(spec: Spec) -> Result:
    if spec.payment_type == "line_of_credit":
        return _loc_a(spec)
    dates = dates_a(spec, spec.payments)
    n = spec.payments
    balance = Fraction(spec.principal)
    balloon = Fraction(spec.balloon)
    rates = [(spec.disbursement_date, spec.nominal_rate)] + [
        (c.effective_date, c.nominal_rate) for c in spec.rate_changes
    ]
    extras = {e.n: Fraction(e.amount) for e in spec.extras}
    periodic_rates: list[Decimal] = []
    payments: list[Decimal] = []
    lines: list[Line] = []
    cumulative = Fraction(0)
    current_nominal: str | None = None
    i = Fraction(0)
    payment = Decimal(0)
    fixed_principal = _cents((balance - balloon) / n)
    for k in range(1, n + 1):
        due, paid = dates[k - 1]
        period_start = spec.disbursement_date if k == 1 else dates[k - 2][0]
        nominal = [r for start, r in rates if start <= period_start][-1]
        if nominal != current_nominal:
            current_nominal = nominal
            i = rate_a(nominal, spec.compounding, spec.payment_frequency)
            periodic_rates.append(_dec(i))
            if spec.payment_type == "blended":
                payment = _blended_payment_a(balance, i, n - k + 1, balloon)
                payments.append(payment)
        opening = balance
        interest = _cents(opening * i)
        extra = Fraction(0)
        if spec.payment_type == "blended":
            pay = Fraction(payment)
            extra = extras.get(k, Fraction(0))
        elif spec.payment_type == "fixed_principal":
            pay = Fraction(fixed_principal) + Fraction(interest)
        else:  # interest_only
            pay = Fraction(interest)
        if k == n or opening + Fraction(interest) <= pay + extra:
            pay, extra = opening + Fraction(interest), Fraction(0)
        principal = pay + extra - Fraction(interest)
        closing = opening - principal
        cumulative += Fraction(interest)
        lines.append(
            Line(
                n=k,
                due=due,
                date=paid,
                opening=_cents(opening),
                payment=_cents(pay + extra),
                interest=interest,
                principal=_cents(principal),
                closing=_cents(closing),
                cumulative_interest=_cents(cumulative),
                extra=_cents(extra),
                unrounded_interest=float(opening * i),
                half_cent_tie=(opening * i * 100) % 1 == Fraction(1, 2),
            )
        )
        balance = closing
        if balance == 0:
            break
    return Result(periodic_rates, payments, lines)


def _dec(value: Fraction) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 28
        return Decimal(value.numerator) / Decimal(value.denominator)


def _loc_a(spec: Spec) -> Result:
    j = Fraction(spec.nominal_rate)
    balance = Fraction(0)
    cumulative = Fraction(0)
    lines: list[Line] = []
    start = spec.disbursement_date
    for k, end in enumerate(spec.statement_dates, start=1):
        opening = balance
        draws = repayments = Fraction(0)
        balance_days = Fraction(0)
        day = start
        while day <= end:
            for event in spec.loc_events:
                if event.date == day:
                    amount = Fraction(event.amount)
                    if event.kind == "draw":
                        balance += amount
                        draws += amount
                    else:
                        balance -= amount
                        repayments += amount
            balance_days += balance
            day += dt.timedelta(days=1)
        interest = _cents(balance_days * j / 365)
        cumulative += Fraction(interest)
        lines.append(
            Line(
                n=k,
                due=end,
                date=end,
                opening=_cents(opening),
                payment=_cents(Fraction(interest) + repayments),
                interest=interest,
                principal=_cents(repayments - draws),
                closing=_cents(balance),
                cumulative_interest=_cents(cumulative),
                draws=_cents(draws),
                repayments=_cents(repayments),
                days=(end - start).days + 1,
                unrounded_interest=float(balance_days * j / 365),
            )
        )
        start = end + dt.timedelta(days=1)
    return Result([_dec(j / 365)], [], lines)


# --------------------------------------------------------------------------------------------
# Calculator B — spreadsheet floats (numpy-financial formulas by hand)
# --------------------------------------------------------------------------------------------


def _round_b(value: float) -> Decimal:
    """Spreadsheet ROUND(x, 2): 15 significant digits of the double, then half-up."""
    return Decimal(f"{value:.15g}").quantize(CENT, rounding=ROUND_HALF_UP)


def rate_b(nominal: str, compounding: str, frequency: str) -> float:
    j = float(nominal)
    p = PAYMENTS_PER_YEAR[frequency]
    if compounding == "simple":
        return j / p
    m = COMPOUNDING_PER_YEAR[compounding]
    if m == p:  # what a spreadsheet user types (=6.99%/12); 1.005825 - 1 would lose digits
        return j / m
    return float((1 + j / m) ** (m / p) - 1)


def pmt_b(rate: float, nper: int, pv: float, fv: float = 0.0) -> float:
    """numpy_financial.pmt(rate, nper, pv, fv, when='end'), by hand."""
    if rate == 0:
        return -(fv + pv) / nper
    growth = (1 + rate) ** nper
    return -(fv + pv * growth) * rate / (growth - 1)


def dates_b(spec: Spec, count: int) -> list[tuple[dt.date, dt.date]]:
    """(nominal, paid) dates with dateutil.relativedelta (which clips to the month's end)."""
    first = spec.first_payment_date
    freq = spec.payment_frequency
    if freq in ("weekly", "bi_weekly"):
        weeks = 1 if freq == "weekly" else 2
        out = [first + relativedelta(weeks=weeks * k) for k in range(count)]
    elif freq == "semi_monthly":
        starts_mid = first.day == 15
        out = []
        for k in range(count):
            half = k + (0 if starts_mid else 1)
            month = first + relativedelta(day=1, months=half // 2)
            out.append(month + relativedelta(day=15 if half % 2 == 0 else 31))
    else:
        out = [first + relativedelta(months=MONTHS_BETWEEN[freq] * k) for k in range(count)]
    holidays = set(spec.holidays)
    rolled = []
    for day in out:
        paid = day
        if spec.business_day_roll:
            while paid.isoweekday() in (6, 7) or paid in holidays:
                paid = paid + relativedelta(days=1)
        rolled.append((day, paid))
    return rolled


def calculate_b(spec: Spec) -> Result:
    if spec.payment_type == "line_of_credit":
        return _loc_b(spec)
    dates = dates_b(spec, spec.payments)
    n = spec.payments
    balance = Decimal(spec.principal)
    balloon = float(spec.balloon)
    extras = {e.n: Decimal(e.amount) for e in spec.extras}
    rate_starts = [(spec.disbursement_date, spec.nominal_rate)] + [
        (c.effective_date, c.nominal_rate) for c in spec.rate_changes
    ]
    rates_seen: list[Decimal] = []
    payments: list[Decimal] = []
    lines: list[Line] = []
    cumulative = Decimal("0.00")
    nominal_now = ""
    r = 0.0
    payment = Decimal(0)
    principal_each = _round_b((float(spec.principal) - balloon) / n)
    for k in range(1, n + 1):
        due, paid = dates[k - 1]
        period_start = spec.disbursement_date if k == 1 else dates[k - 2][0]
        nominal = nominal_now
        for start, value in rate_starts:
            if start <= period_start:
                nominal = value
        if nominal != nominal_now:
            nominal_now = nominal
            r = rate_b(nominal, spec.compounding, spec.payment_frequency)
            rates_seen.append(Decimal(repr(r)))
            if spec.payment_type == "blended":
                payment = _round_b(-pmt_b(r, n - k + 1, float(balance), -balloon))
                payments.append(payment)
        opening = balance
        raw = float(opening) * r
        interest = _round_b(raw)
        extra = Decimal("0.00")
        if spec.payment_type == "blended":
            pay = payment
            extra = extras.get(k, Decimal("0.00"))
        elif spec.payment_type == "fixed_principal":
            pay = principal_each + interest
        else:
            pay = interest
        if k == n or opening + interest <= pay + extra:
            pay, extra = opening + interest, Decimal("0.00")
        principal = pay + extra - interest
        cumulative += interest
        lines.append(
            Line(
                n=k,
                due=due,
                date=paid,
                opening=opening,
                payment=pay + extra,
                interest=interest,
                principal=principal,
                closing=opening - principal,
                cumulative_interest=cumulative,
                extra=extra,
                unrounded_interest=raw,
            )
        )
        balance = opening - principal
        if balance == 0:
            break
    return Result(rates_seen, payments, lines)


def _loc_b(spec: Spec) -> Result:
    """Balance × days per segment between events, in floats."""
    j = float(spec.nominal_rate)
    lines: list[Line] = []
    balance = 0.0
    cumulative = Decimal("0.00")
    start = spec.disbursement_date
    for k, end in enumerate(spec.statement_dates, start=1):
        opening = balance
        draws = sum(
            float(e.amount) for e in spec.loc_events if start <= e.date <= end and e.kind == "draw"
        )
        repayments = sum(
            float(e.amount) for e in spec.loc_events if start <= e.date <= end and e.kind != "draw"
        )
        # segments: from start (or an event date) up to the next event date / end + 1
        cuts = sorted({e.date for e in spec.loc_events if start <= e.date <= end} | {start})
        raw = 0.0
        for idx, cut in enumerate(cuts):
            for e in spec.loc_events:
                if e.date == cut:
                    balance += float(e.amount) if e.kind == "draw" else -float(e.amount)
            upto = cuts[idx + 1] if idx + 1 < len(cuts) else end + relativedelta(days=1)
            raw += balance * (upto - cut).days * j / 365
        interest = _round_b(raw)
        cumulative += interest
        lines.append(
            Line(
                n=k,
                due=end,
                date=end,
                opening=_round_b(opening),
                payment=interest + _round_b(repayments),
                interest=interest,
                principal=_round_b(repayments - draws),
                closing=_round_b(balance),
                cumulative_interest=cumulative,
                draws=_round_b(draws),
                repayments=_round_b(repayments),
                days=(end - start).days + 1,
                unrounded_interest=raw,
            )
        )
        start = end + relativedelta(days=1)
    return Result([Decimal(repr(j / 365))], [], lines)


# --------------------------------------------------------------------------------------------
# Comparison and fixture writing
# --------------------------------------------------------------------------------------------

FIELDS: tuple[str, ...] = ("n", "due", "date", "opening", "payment", "interest", "principal")
FIELDS += ("closing", "cumulative_interest", "extra", "draws", "repayments", "days")


def compare(a: Result, b: Result) -> dict[str, Any]:
    """Line-by-line agreement of the two calculators."""
    differences = []
    if len(a.lines) != len(b.lines):
        differences.append(f"line count {len(a.lines)} vs {len(b.lines)}")
    for la, lb in zip(a.lines, b.lines, strict=False):
        for name in FIELDS:
            if getattr(la, name) != getattr(lb, name):
                differences.append(
                    f"line {la.n} {name}: {getattr(la, name)} vs {getattr(lb, name)}"
                )
    if a.payments != b.payments:
        differences.append(f"payments {a.payments} vs {b.payments}")
    gap = max(
        (
            abs(la.unrounded_interest - lb.unrounded_interest)
            for la, lb in zip(a.lines, b.lines, strict=False)
        ),
        default=0.0,
    )
    rate_gap = max(
        (
            abs(float(ra) - float(rb))
            for ra, rb in zip(a.periodic_rates, b.periodic_rates, strict=False)
        ),
        default=0.0,
    )
    return {
        "lines_compared": min(len(a.lines), len(b.lines)),
        "differences": differences,
        "max_unrounded_interest_gap": float(f"{gap:.3g}"),
        "max_periodic_rate_gap": float(f"{rate_gap:.3g}"),
    }


def _money(value: Decimal) -> str:
    return str(value.quantize(CENT))


def _line_dict(spec: Spec, line: Line) -> dict[str, Any]:
    out: dict[str, Any] = {"n": line.n, "date": line.date.isoformat()}
    if line.due != line.date:
        out["due"] = line.due.isoformat()
    if spec.payment_type == "line_of_credit":
        out["days"] = line.days
    out["opening"] = _money(line.opening)
    if spec.payment_type == "line_of_credit":
        out["draws"] = _money(line.draws)
        out["repayments"] = _money(line.repayments)
    out["payment"] = _money(line.payment)
    if line.extra:
        out["extra"] = _money(line.extra)
    out["interest"] = _money(line.interest)
    out["principal"] = _money(line.principal)
    out["closing"] = _money(line.closing)
    out["cumulative_interest"] = _money(line.cumulative_interest)
    return out


CONVENTIONS = (
    "Periodic rate i = (1 + j/m)^(m/p) - 1 (simple: j/p), held to 28 significant digits.",
    "Line interest = opening x i, rounded half-up to the cent; principal = payment - interest.",
    "Blended payment = (P - B*v^n)*i/(1 - v^n), rounded half-up; 0 %: (P - B)/n.",
    "The last payment = opening + interest: it absorbs the rounding residual (and any balloon).",
    "Dates keep the first payment's day, clipped to the month's end; semi-monthly 15th and last.",
    "Business-day roll (when on) moves the paid date only; the nominal date anchors the next one.",
    "Rate change (periodic basis): new rate from the first period starting on/after its date.",
    "Extra payment: all to principal with the scheduled payment; payment kept, term shortens.",
    "Daily basis: sum of end-of-day balances x j/365 per period, rounded once, paid on the date.",
)


def fixture(spec: Spec) -> tuple[dict[str, Any], dict[str, Any]]:
    a = calculate_a(spec)
    b = calculate_b(spec)
    check = compare(a, b)
    lines = a.lines
    terms: dict[str, Any] = {
        "currency": spec.currency,
        "principal": spec.principal,
        "nominal_rate": spec.nominal_rate,
        "compounding": spec.compounding,
        "payment_frequency": spec.payment_frequency,
        "payments": spec.payments,
        "disbursement_date": spec.disbursement_date.isoformat(),
        "first_payment_date": spec.first_payment_date.isoformat(),
        "payment_type": spec.payment_type,
        "balloon": spec.balloon,
        "business_day_roll": spec.business_day_roll,
    }
    if spec.holidays:
        terms["holidays"] = [d.isoformat() for d in spec.holidays]
    events: list[dict[str, Any]] = []
    for change in spec.rate_changes:
        events.append(
            {
                "kind": "rate_change",
                "effective_date": change.effective_date.isoformat(),
                "nominal_rate": change.nominal_rate,
            }
        )
    for extra in spec.extras:
        events.append({"kind": "extra_payment", "with_payment": extra.n, "amount": extra.amount})
    for loc in spec.loc_events:
        events.append({"kind": loc.kind, "date": loc.date.isoformat(), "amount": loc.amount})
    total_interest = sum((ln.interest for ln in lines), Decimal("0.00"))
    total_paid = sum((ln.payment for ln in lines), Decimal("0.00"))
    expected: dict[str, Any] = {
        "periodic_rates": [str(r) for r in a.periodic_rates],
        "payments": [_money(p) for p in a.payments],
        "final_payment": _money(lines[-1].payment),
        "count": len(lines),
        "total_interest": _money(total_interest),
        "total_paid": _money(total_paid),
        "payoff_date": lines[-1].date.isoformat(),
        "closing_balance": _money(lines[-1].closing),
    }
    if spec.payment_type == "line_of_credit":
        expected["statement_dates"] = [d.isoformat() for d in spec.statement_dates]
        for key in ("payments", "final_payment", "payoff_date"):
            expected.pop(key)
    verification = {
        "calculator_a": "exact rationals (fractions.Fraction); fractional powers as p-th roots by "
        "integer Newton iteration to 80 places; rate then rounded to 28 significant digits; "
        "dates by calendar.monthrange (tests/loan_reference_calculators.py).",
        "calculator_b": "IEEE-754 floats with the numpy-financial pmt/ipmt formulas by hand and "
        "spreadsheet ROUND (15 significant digits, half-up); dates by dateutil.relativedelta.",
        "lines_compared": check["lines_compared"],
        "differences": len(check["differences"]),
        "max_unrounded_interest_gap": check["max_unrounded_interest_gap"],
        "max_periodic_rate_gap": check["max_periodic_rate_gap"],
        "half_cent_ties": [ln.n for ln in lines if ln.half_cent_tie],
        "expected_from": "calculator A (B agrees on every line to the cent)",
    }
    if spec.anchor:
        verification["published_anchor"] = spec.anchor
    data: dict[str, Any] = {
        "id": spec.id,
        "title": spec.title,
        "terms": terms,
        "events": events,
        "conventions": list(CONVENTIONS),
        "notes": list(spec.notes),
        "verification": verification,
        "expected": expected,
        "lines": [_line_dict(spec, ln) for ln in lines],
    }
    return data, check


@dataclass(frozen=True)
class DateCase:
    name: str
    frequency: str
    first: dt.date
    count: int
    business_day_roll: bool = False
    holidays: tuple[dt.date, ...] = ()
    note: str = ""


DATE_CASES: tuple[DateCase, ...] = (
    DateCase("monthly_31_jan", "monthly", _d("2027-01-31"), 14, note="31 Jan → 28 Feb, 31 Mar …"),
    DateCase("monthly_31_jan_leap", "monthly", _d("2028-01-31"), 3, note="29 Feb in a leap year"),
    DateCase("monthly_30_jan", "monthly", _d("2027-01-30"), 4, note="30th: 28 Feb, then 30 Mar"),
    DateCase("monthly_29th", "monthly", _d("2027-12-29"), 4, note="29th: 29 Feb in 2028"),
    DateCase("monthly_30_apr", "monthly", _d("2027-04-30"), 4, note="day 30 is kept: 30 May"),
    DateCase("monthly_1st", "monthly", _d("2026-12-01"), 3),
    DateCase("quarterly_31_jan", "quarterly", _d("2027-01-31"), 6),
    DateCase("quarterly_30_nov", "quarterly", _d("2027-11-30"), 3, note="30 Nov → 29 Feb 2028"),
    DateCase("annual_29_feb", "annual", _d("2028-02-29"), 5, note="leap day → 28 Feb, 29 Feb 2032"),
    DateCase("annual_31_dec", "annual", _d("2026-12-31"), 3),
    DateCase("semi_monthly_from_15th", "semi_monthly", _d("2027-01-15"), 8),
    DateCase("semi_monthly_from_month_end", "semi_monthly", _d("2027-01-31"), 6),
    DateCase("semi_monthly_leap", "semi_monthly", _d("2028-02-15"), 3),
    DateCase("weekly", "weekly", _d("2026-12-24"), 4, note="across the year end"),
    DateCase("bi_weekly", "bi_weekly", _d("2027-02-19"), 4),
    DateCase(
        "monthly_1st_rolled",
        "monthly",
        _d("2026-12-01"),
        13,
        business_day_roll=True,
        holidays=FEDERAL_2027,
        note="1 Jan 2027 holiday → Mon 4 Jan; Saturdays/Sundays → Monday; anchor kept",
    ),
    DateCase(
        "monthly_31_jan_rolled",
        "monthly",
        _d("2027-01-31"),
        12,
        business_day_roll=True,
        holidays=FEDERAL_2027,
        note="31 Jan 2027 is a Sunday → 1 Feb; 31 Jul Sat → 2 Aug; 31 Oct Sun → 1 Nov",
    ),
    DateCase(
        "weekly_rolled_christmas",
        "weekly",
        _d("2027-12-20"),
        3,
        business_day_roll=True,
        holidays=FEDERAL_2027,
        note="Mon 27 Dec and Tue 28 Dec 2027 are the observed Christmas and Boxing Day",
    ),
)


def date_fixture() -> tuple[dict[str, Any], list[str]]:
    cases = []
    problems = []
    for case in DATE_CASES:
        spec = Spec(
            id=case.name,
            title="",
            currency="CAD",
            principal="0",
            nominal_rate="0",
            compounding="monthly",
            payment_frequency=case.frequency,
            payments=case.count,
            disbursement_date=case.first,
            first_payment_date=case.first,
            payment_type="blended",
            business_day_roll=case.business_day_roll,
            holidays=case.holidays,
        )
        a, b = dates_a(spec, case.count), dates_b(spec, case.count)
        if a != b:
            problems.append(case.name)
        row: dict[str, Any] = {
            "name": case.name,
            "frequency": case.frequency,
            "first_payment_date": case.first.isoformat(),
            "count": case.count,
            "business_day_roll": case.business_day_roll,
        }
        if case.holidays:
            row["holidays"] = "federal_2027"
        if case.note:
            row["note"] = case.note
        row["nominal"] = [d.isoformat() for d, _ in a]
        if case.business_day_roll:
            row["paid"] = [p.isoformat() for _, p in a]
        cases.append(row)
    data = {
        "description": "Payment dates by frequency (FN-02-T05). Calculator A (calendar.monthrange) "
        "and calculator B (dateutil.relativedelta) agree on every date. Monthly-type dates keep "
        "the first payment's day, clipped to the month's last day; semi-monthly is the 15th and "
        "the last day; with the roll on, a weekend or listed holiday moves the paid date to the "
        "next business day and the nominal date anchors the next payment.",
        "holiday_sets": {"federal_2027": [d.isoformat() for d in FEDERAL_2027]},
        "cases": cases,
    }
    return data, problems


DATES_HEADER = (
    "# FN-02-T02/T05 — reference payment dates. Written by tests/loan_reference_calculators.py\n"
    "# from two independent date calculators (never by the engine); regenerate with\n"
    "# `python -m tests.loan_reference_calculators --write` from backend/.\n"
)

HEADER = (
    "# FN-02-T02 — reference loan fixture. Written by tests/loan_reference_calculators.py from\n"
    "# two independent calculators (never by the engine); edit only with the accountant's\n"
    "# sign-off; regenerate from backend/ with\n"
    "#   python -m tests.loan_reference_calculators --write\n"
)


def _dump(data: dict[str, Any]) -> str:
    head = {k: v for k, v in data.items() if k != "lines"}
    text = yaml.safe_dump(head, sort_keys=False, allow_unicode=True, width=100)
    rows = "\n".join(
        "- " + yaml.safe_dump(row, default_flow_style=True, sort_keys=False, width=1000).strip()
        for row in data["lines"]
    )
    return HEADER + text + "lines:\n" + rows + "\n"


def main(argv: Sequence[str] | None = None, out: Callable[[str], None] = print) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="write the YAML fixtures")
    args = parser.parse_args(argv)
    failures = 0
    for spec in SPECS:
        data, check = fixture(spec)
        status = "agree" if not check["differences"] else "DISAGREE"
        failures += bool(check["differences"])
        out(
            f"{spec.id:22} {status} lines={check['lines_compared']:3} "
            f"gap={check['max_unrounded_interest_gap']:.1e} {check['differences'][:3]}"
        )
        if args.write and not check["differences"]:
            FIXTURES.mkdir(parents=True, exist_ok=True)
            (FIXTURES / f"{spec.id}.yaml").write_text(_dump(data), encoding="utf-8")
    dates, problems = date_fixture()
    out(f"payment dates          {'agree' if not problems else 'DISAGREE'} {problems}")
    failures += len(problems)
    if args.write and not problems:
        text = yaml.safe_dump(dates, sort_keys=False, allow_unicode=True, width=100)
        (FIXTURES.parent / "payment_dates.yaml").write_text(DATES_HEADER + text, encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
