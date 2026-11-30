"""Periodic-rate converter (FN-02-T04).

A lender quotes a **nominal annual rate** ``j`` compounded ``m`` times a year; payments fall ``p``
times a year. The rate charged for one payment period is the effective periodic rate

    i = (1 + j/m)^(m/p) − 1

(FN-02 card; ADR-007 loan engine). The cases:

- ``m = p`` (6.99 % compounded monthly, monthly payments): ``i = j/m`` exactly (0.005825);
- ``m`` a multiple of ``p`` (monthly compounding, quarterly payments): a whole power, exact;
- otherwise a fractional power (a Canadian mortgage: 4.79 % compounded semi-annually, monthly
  payments → ``1.02395^(1/6) − 1``), worked out at 60 digits;
- **simple** interest (no compounding inside the year): ``i = j/p``;
- **daily** compounding: ``m = 365``. A daily-*basis* loan (a line of credit) does not use a
  periodic rate at all: it charges ``daily_rate(j) = j/365`` on each day's balance (actual/365,
  also in leap years — FN-02-T08).

Every rate is returned as a ``Decimal`` held to **28 significant digits** (``RATE_CONTEXT``,
half-even like the ``decimal`` default), whatever the caller's decimal context is. Rates are
fractions (``Decimal("0.0699")`` for 6.99 %), never floats.

Pure Python — no ORM: the Loan model (FN-01) passes its fields in.
"""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum

#: Precision of every rate the engine works with (FN-02-T04: "Decimal, 28 digits").
RATE_CONTEXT = Context(prec=28, rounding=ROUND_HALF_EVEN)
#: Working precision of fractional powers before they are rounded to ``RATE_CONTEXT``.
_WORKING_PRECISION = 60
#: Day count of a daily-basis loan: actual/365 (a leap year still divides by 365).
DAYS_IN_YEAR = 365


class Compounding(StrEnum):
    """How often interest compounds in a year (``Loan.compounding``, FN-01)."""

    MONTHLY = "monthly"
    SEMI_ANNUAL = "semi_annual"
    ANNUAL = "annual"
    DAILY = "daily"
    SIMPLE = "simple"

    @property
    def per_year(self) -> int | None:
        """``m``; ``None`` for simple interest (no compounding within the year)."""
        return _COMPOUNDING_PER_YEAR[self]


class PaymentFrequency(StrEnum):
    """How often payments fall (``Loan.payment_frequency``, FN-01)."""

    WEEKLY = "weekly"
    BI_WEEKLY = "bi_weekly"
    SEMI_MONTHLY = "semi_monthly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"

    @property
    def per_year(self) -> int:
        """``p``: 52, 26, 24, 12, 4 or 1."""
        return _PAYMENTS_PER_YEAR[self]


_COMPOUNDING_PER_YEAR: dict[Compounding, int | None] = {
    Compounding.MONTHLY: 12,
    Compounding.SEMI_ANNUAL: 2,
    Compounding.ANNUAL: 1,
    Compounding.DAILY: DAYS_IN_YEAR,
    Compounding.SIMPLE: None,
}
_PAYMENTS_PER_YEAR: dict[PaymentFrequency, int] = {
    PaymentFrequency.WEEKLY: 52,
    PaymentFrequency.BI_WEEKLY: 26,
    PaymentFrequency.SEMI_MONTHLY: 24,
    PaymentFrequency.MONTHLY: 12,
    PaymentFrequency.QUARTERLY: 4,
    PaymentFrequency.ANNUAL: 1,
}


def as_rate(value: Decimal | str | int) -> Decimal:
    """A nominal annual rate as a ``Decimal`` fraction (0.0699 for 6.99 %); never a float."""
    if isinstance(value, float):
        raise TypeError("Pass the rate as a Decimal or a string (e.g. '0.0699'), not a float.")
    rate = Decimal(value)
    if not rate.is_finite():
        raise ValueError(f"The annual rate must be a number, not {value!r}.")
    if rate < 0:
        raise ValueError("The annual rate can't be negative. Enter 0 for an interest-free loan.")
    return rate


def periodic_rate(
    nominal_rate: Decimal | str | int,
    compounding: Compounding | str,
    payment_frequency: PaymentFrequency | str,
) -> Decimal:
    """Effective rate per payment period, ``(1 + j/m)^(m/p) − 1``, to 28 significant digits.

    >>> periodic_rate(Decimal("0.0699"), "monthly", "monthly")
    Decimal('0.005825')
    >>> periodic_rate(Decimal("0.0479"), "semi_annual", "monthly")
    Decimal('0.003952406455044746326861574681')
    """
    j = as_rate(nominal_rate)
    m = Compounding(compounding).per_year
    p = PaymentFrequency(payment_frequency).per_year
    with localcontext(RATE_CONTEXT):
        if j == 0:
            return Decimal(0)
        if m is None:  # simple interest
            return j / p
        if m == p:
            return j / m
    with localcontext(Context(prec=_WORKING_PRECISION, rounding=ROUND_HALF_EVEN)) as ctx:
        base = 1 + j / m
        # a whole power is exact; a fractional one is correctly rounded at 60 digits
        exponent = Decimal(m // p) if m % p == 0 else Decimal(m) / Decimal(p)
        exact = ctx.subtract(base**exponent, 1)
    return RATE_CONTEXT.plus(exact)


def daily_rate(nominal_rate: Decimal | str | int) -> Decimal:
    """Rate per day of a daily-basis loan: ``j / 365`` (actual/365), to 28 significant digits."""
    j = as_rate(nominal_rate)
    with localcontext(RATE_CONTEXT):
        return j / DAYS_IN_YEAR if j else Decimal(0)
