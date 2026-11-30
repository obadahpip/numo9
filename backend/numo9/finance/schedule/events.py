"""Recalculation events of a loan schedule (FN-02-T10, ADR-0010 §4–§5).

Each event has the ``date`` it takes effect and, once recorded, ``from_n`` — the number of the
first payment it changes. ``from_n`` is worked out when the event is recorded (``resolve_from``)
and stored with it, so replaying the events later (the next recalculation) changes exactly the
same payments, whatever has been posted since. An event recorded with no ``from_n`` gets its
natural payment, never one already kept unchanged (a copied / posted line):

- ``RateChange`` — the new nominal rate applies to the periods that **start** on or after its
  date (``next_period``); the remaining balance is re-amortised over the remaining payments. With
  ``split_by_days`` the period the date falls in pays the old rate for its days before the date
  and the new one after (daily-basis loans always count days).
- ``ExtraPayment`` — paid entirely to principal with the first payment due on or after its date
  (``recurring``: with every payment from then on, up to ``until``); the regular payment stays,
  so the term shortens; more than what is owed pays the loan off.
- ``PaymentHoliday`` — the ``payments`` payments due on or after its date are skipped: nothing is
  paid, the interest is capitalised; the balance is then re-amortised over the remaining payments
  (the term does not move). The last payment can't be skipped.
- ``Restructure`` — from the first payment due on or after its date: a new nominal rate, a new
  number of remaining payments (the term moves), a new payment type or the lender's payment;
  then re-amortised.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from numo9.finance.schedule.terms import PaymentType


class EventKind(StrEnum):
    RATE_CHANGE = "rate_change"
    EXTRA_PAYMENT = "extra_payment"
    PAYMENT_HOLIDAY = "payment_holiday"
    RESTRUCTURE = "restructure"


@dataclass(frozen=True)
class RateChange:
    date: dt.date
    nominal_rate: Decimal  # a fraction (0.075 for 7.5 %)
    from_n: int | None = None

    kind = EventKind.RATE_CHANGE


@dataclass(frozen=True)
class ExtraPayment:
    date: dt.date
    amount: Decimal
    recurring: bool = False
    until: dt.date | None = None
    from_n: int | None = None

    kind = EventKind.EXTRA_PAYMENT

    def __post_init__(self) -> None:
        if self.amount <= 0:
            raise ValueError("An extra payment must be above zero.")
        if self.until is not None and self.until < self.date:
            raise ValueError("A recurring extra payment can't end before it starts.")


@dataclass(frozen=True)
class PaymentHoliday:
    date: dt.date
    payments: int = 1
    from_n: int | None = None

    kind = EventKind.PAYMENT_HOLIDAY

    def __post_init__(self) -> None:
        if self.payments < 1:
            raise ValueError("A payment holiday skips at least one payment.")


@dataclass(frozen=True)
class Restructure:
    date: dt.date
    nominal_rate: Decimal | None = None
    remaining_payments: int | None = None
    payment_type: PaymentType | None = None
    payment_amount: Decimal | None = None
    from_n: int | None = None

    kind = EventKind.RESTRUCTURE

    def __post_init__(self) -> None:
        if self.remaining_payments is not None and self.remaining_payments < 1:
            raise ValueError("A restructured loan needs at least one remaining payment.")
        if self.payment_type is PaymentType.CUSTOM and not self.payment_amount:
            raise ValueError("A custom payment needs the lender's payment amount.")
        if self.nominal_rate is not None and self.nominal_rate < 0:
            raise ValueError("The annual rate can't be negative.")


Event = RateChange | ExtraPayment | PaymentHoliday | Restructure
