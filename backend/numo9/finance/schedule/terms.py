"""Loan terms in, schedule lines out — the engine's plain data (FN-02).

``LoanTerms`` carries what a schedule needs from a loan (the FN-01 ``Loan`` model maps its fields
onto it); ``ScheduleLine`` and ``Schedule`` are what the generators return (FN-02-T03 stores them
as ``LoanScheduleVersion`` / ``LoanScheduleLine``). Money is ``Decimal`` in cents; rates are
``Decimal`` fractions; no floats, no ORM.

Rounding (FN-02 card): every amount of a line is rounded **half-up to the cent**
(``round_cent``); products are worked at ``WORK_CONTEXT`` precision first so that the only
rounding is the one to the cent.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from enum import StrEnum

from numo9.finance.schedule.dates import BusinessCalendar
from numo9.finance.schedule.rates import Compounding, PaymentFrequency, as_rate

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
#: Wide enough that balance × 28-digit rate is exact before it is rounded to the cent.
WORK_CONTEXT = Context(prec=60, rounding=ROUND_HALF_UP)


def round_cent(value: Decimal) -> Decimal:
    """Half-up to the cent (−0.005 → −0.01), the rounding of every schedule amount."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def interest_for(balance: Decimal, rate: Decimal) -> Decimal:
    """``balance × rate`` worked exactly, then rounded half-up to the cent."""
    with localcontext(WORK_CONTEXT):
        return round_cent(balance * rate)


class LineStatus(StrEnum):
    """Status of a schedule line (``LoanScheduleLine.status``, FN-02-T03)."""

    SCHEDULED = "scheduled"
    POSTED = "posted"  # posted by FN-03: immutable, copied unchanged by every recalculation
    SKIPPED = "skipped"  # a payment holiday: nothing paid, the interest is capitalised


class RateChangeBasis(StrEnum):
    """How a rate change inside a payment period applies (``Loan.rate_change_basis``,
    ADR-0010 §4); daily-basis loans always split by days."""

    NEXT_PERIOD = "next_period"
    SPLIT_BY_DAYS = "split_by_days"


class PaymentType(StrEnum):
    """How each payment is made up (``Loan.payment_type``, FN-01)."""

    BLENDED = "blended"  # level payment of principal + interest (annuity)
    FIXED_PRINCIPAL = "fixed_principal"  # same principal each period plus interest
    INTEREST_ONLY = "interest_only"  # interest each period, the principal with the last
    CUSTOM = "custom"  # the lender's stated payment (``LoanTerms.payment_amount``)


def _money(value: Decimal | str | int, what: str) -> Decimal:
    if isinstance(value, float):
        raise TypeError(f"Pass the {what} as a Decimal or a string, not a float.")
    amount = Decimal(value)
    if not amount.is_finite() or amount != amount.quantize(CENT):
        raise ValueError(f"The {what} must be an amount in cents, not {value!r}.")
    return amount.quantize(CENT)


@dataclass(frozen=True)
class LoanTerms:
    """The contractual terms a schedule is generated from.

    ``nominal_rate`` is the annual rate as a fraction (``Decimal("0.0699")`` for 6.99 %);
    ``payments`` is the number of payments ``n``; ``balloon`` is paid with the last payment;
    ``payment_amount`` is the lender's stated payment of a ``custom`` loan (ignored otherwise);
    ``daily_basis`` charges actual/365 interest on the balance up to each actual payment date
    (FN-02-T08) instead of the periodic rate — it needs the ``disbursement_date``;
    ``calendar`` is used for the business-day roll (default: federal holidays).
    """

    principal: Decimal
    nominal_rate: Decimal
    payments: int
    first_payment_date: dt.date
    compounding: Compounding = Compounding.MONTHLY
    payment_frequency: PaymentFrequency = PaymentFrequency.MONTHLY
    payment_type: PaymentType = PaymentType.BLENDED
    balloon: Decimal = ZERO
    disbursement_date: dt.date | None = None
    business_day_roll: bool = False
    currency: str = "CAD"
    payment_amount: Decimal | None = None
    daily_basis: bool = False
    rate_change_basis: RateChangeBasis = RateChangeBasis.NEXT_PERIOD
    calendar: BusinessCalendar | None = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        set_ = object.__setattr__
        set_(self, "principal", _money(self.principal, "loan amount"))
        set_(self, "balloon", _money(self.balloon, "balloon"))
        set_(self, "nominal_rate", as_rate(self.nominal_rate))
        set_(self, "compounding", Compounding(self.compounding))
        set_(self, "payment_frequency", PaymentFrequency(self.payment_frequency))
        set_(self, "payment_type", PaymentType(self.payment_type))
        set_(self, "rate_change_basis", RateChangeBasis(self.rate_change_basis))
        if self.payment_amount is not None:
            set_(self, "payment_amount", _money(self.payment_amount, "payment"))
        if self.principal <= 0:
            raise ValueError("The loan amount must be above zero.")
        if self.payments < 1:
            raise ValueError("A loan needs at least one payment.")
        if not ZERO <= self.balloon < self.principal:
            raise ValueError("The balloon must be zero or more and less than the loan amount.")
        if self.payment_type is PaymentType.INTEREST_ONLY and self.balloon:
            raise ValueError(
                "An interest-only loan repays all of its principal with the last payment; "
                "it has no separate balloon."
            )
        if self.payment_type is PaymentType.CUSTOM and (
            self.payment_amount is None or self.payment_amount <= 0
        ):
            raise ValueError("A custom payment loan needs the lender's payment amount.")
        if self.daily_basis and self.disbursement_date is None:
            raise ValueError("A daily-basis loan needs its disbursement date to count the days.")
        if self.disbursement_date and self.disbursement_date > self.first_payment_date:
            raise ValueError(
                f"The first payment ({self.first_payment_date.isoformat()}) can't be before the "
                f"loan is paid out ({self.disbursement_date.isoformat()})."
            )


@dataclass(frozen=True)
class ScheduleLine:
    n: int
    due: dt.date  # contractual date
    date: dt.date  # payment date (``due`` after the business-day roll)
    opening: Decimal
    payment: Decimal
    interest: Decimal
    principal: Decimal
    closing: Decimal
    cumulative_interest: Decimal
    extra: Decimal = ZERO  # extra / early repayment paid with this payment (in ``payment``)
    status: LineStatus = LineStatus.SCHEDULED

    @property
    def negative_amortisation(self) -> bool:
        """The payment didn't cover the interest: the balance grew (ADR-0010 §2, flagged). A
        skipped payment (payment holiday) capitalises its interest without being flagged."""
        return (
            self.status is not LineStatus.SKIPPED
            and self.principal < 0
            and self.payment < self.interest
        )


@dataclass(frozen=True)
class Schedule:
    terms: LoanTerms
    periodic_rate: Decimal
    payment: Decimal  # the regular payment (the first one when events change it)
    lines: tuple[ScheduleLine, ...]
    #: every regular payment of a level-payment loan, in order (a new one after each
    #: re-amortisation: rate change, payment holiday, restructure)
    payments: tuple[Decimal, ...] = ()

    @property
    def count(self) -> int:
        return len(self.lines)

    @property
    def final_payment(self) -> Decimal:
        return self.lines[-1].payment

    @property
    def total_interest(self) -> Decimal:
        return self.lines[-1].cumulative_interest

    @property
    def total_paid(self) -> Decimal:
        return sum((line.payment for line in self.lines), ZERO)

    @property
    def payoff_date(self) -> dt.date:
        return self.lines[-1].date
