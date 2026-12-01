"""Daily-basis interest and the line-of-credit schedule (FN-02-T08, ADR-0010 §1).

A daily-basis loan — a revolving line of credit, or a term loan the lender charges on the daily
balance (``Loan.daily_balance_basis``) — is charged **actual/365** on each day's **end-of-day
balance**:

    interest of a period = Σ over its days of balance_d × j_d / 365

summed exactly and rounded **once per period**, half-up to the cent. ``j_d`` is the nominal rate in
force on day ``d`` (a rate change splits the period by days — daily-basis loans always do). A leap
year still divides by 365.

Days of a period: the first runs from the opening (disbursement) date **inclusive** to the
statement date inclusive; every later one from the day after the previous statement date to its
statement date inclusive. A draw counts from its date (it is in that day's end-of-day balance), a
repayment stops counting on its date.

``loc_schedule`` makes one line per statement date: ``payment = interest + repayments``,
``principal = repayments − draws`` (negative when the period's net is a draw), ``closing`` the
end-of-day balance of the statement date. Interest is paid on the statement date, never
capitalised. ``days_interest`` is the same sum for a balance that stays put, used by the term-loan
generator for daily-basis loans (interest to the actual payment date).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext

from numo9.finance.schedule.rates import DAYS_IN_YEAR, as_rate
from numo9.finance.schedule.terms import WORK_CONTEXT, ZERO, ScheduleLine, round_cent

ONE_DAY = dt.timedelta(days=1)


@dataclass(frozen=True)
class BalanceEvent:
    """A draw (``amount`` > 0, the balance owed goes up) or a repayment (``amount`` < 0)."""

    date: dt.date
    amount: Decimal

    @classmethod
    def draw(cls, date: dt.date, amount: Decimal | str) -> BalanceEvent:
        return cls(date, Decimal(amount))

    @classmethod
    def repayment(cls, date: dt.date, amount: Decimal | str) -> BalanceEvent:
        return cls(date, -Decimal(amount))


@dataclass(frozen=True)
class RateStep:
    """The nominal annual rate (a fraction) in force from ``effective_date`` on."""

    effective_date: dt.date
    nominal_rate: Decimal


class RateTimeline:
    """The nominal rate in force on any day: the base rate, then each step from its date."""

    def __init__(self, base: Decimal | str, steps: Iterable[RateStep] = ()) -> None:
        self.base = as_rate(base)
        self.steps = tuple(
            sorted(
                (RateStep(s.effective_date, as_rate(s.nominal_rate)) for s in steps),
                key=lambda s: s.effective_date,
            )
        )

    def on(self, day: dt.date) -> Decimal:
        rate = self.base
        for step in self.steps:
            if step.effective_date > day:
                break
            rate = step.nominal_rate
        return rate

    def segments(self, first: dt.date, last: dt.date) -> list[tuple[int, Decimal]]:
        """``(days, rate)`` runs covering ``first`` … ``last`` inclusive."""
        out: list[tuple[int, Decimal]] = []
        day = first
        while day <= last:
            rate = self.on(day)
            following = [s.effective_date for s in self.steps if day < s.effective_date <= last]
            end = (following[0] - ONE_DAY) if following else last
            out.append(((end - day).days + 1, rate))
            day = end + ONE_DAY
        return out


def days_interest(balance: Decimal, first: dt.date, last: dt.date, rates: RateTimeline) -> Decimal:
    """Interest on a ``balance`` that stays put from ``first`` to ``last`` inclusive, actual/365,
    rounded once (0 for an empty range)."""
    if last < first:
        return ZERO
    with localcontext(WORK_CONTEXT):
        exact = sum(
            (balance * days * rate for days, rate in rates.segments(first, last)), Decimal(0)
        )
        return round_cent(exact / DAYS_IN_YEAR)


@dataclass(frozen=True)
class DailyLine(ScheduleLine):
    """A statement period of a line of credit."""

    draws: Decimal = ZERO
    repayments: Decimal = ZERO
    days: int = 0


@dataclass(frozen=True)
class DailySchedule:
    """The statement lines of a line of credit."""

    lines: tuple[DailyLine, ...]
    daily_rate: Decimal  # j / 365 of the base rate, 28 digits (for display)

    @property
    def count(self) -> int:
        return len(self.lines)

    @property
    def total_interest(self) -> Decimal:
        return self.lines[-1].cumulative_interest if self.lines else ZERO

    @property
    def total_paid(self) -> Decimal:
        return sum((line.payment for line in self.lines), ZERO)

    @property
    def closing_balance(self) -> Decimal:
        return self.lines[-1].closing if self.lines else ZERO


def loc_schedule(
    opening_date: dt.date,
    statement_dates: Sequence[dt.date],
    events: Iterable[BalanceEvent],
    nominal_rate: Decimal | str,
    *,
    rate_changes: Iterable[RateStep] = (),
    opening_balance: Decimal = ZERO,
) -> DailySchedule:
    """One line per statement date (see the module docstring). Events before ``opening_date``
    are part of ``opening_balance``' history and must be included in it, not passed."""
    from numo9.finance.schedule.rates import daily_rate

    dates = list(statement_dates)
    if any(b <= a for a, b in zip(dates, dates[1:], strict=False)):
        raise ValueError("Statement dates must be in order, one per period.")
    if dates and dates[0] < opening_date:
        raise ValueError("The first statement date can't be before the opening date.")
    rates = RateTimeline(nominal_rate, rate_changes)
    by_day: dict[dt.date, list[Decimal]] = {}
    for event in events:
        if event.date < opening_date:
            raise ValueError(
                f"The {event.date.isoformat()} event is before the opening date "
                f"({opening_date.isoformat()}); include it in the opening balance."
            )
        by_day.setdefault(event.date, []).append(event.amount)
    lines: list[DailyLine] = []
    balance = opening_balance
    cumulative = ZERO
    start = opening_date
    with localcontext(WORK_CONTEXT):
        for n, end in enumerate(dates, start=1):
            opening = balance
            draws = repayments = ZERO
            exact = Decimal(0)
            day = start
            while day <= end:
                for moved in by_day.get(day, ()):
                    balance += moved
                    if moved > 0:
                        draws += moved
                    else:
                        repayments -= moved
                exact += balance * rates.on(day)
                day += ONE_DAY
            interest = round_cent(exact / DAYS_IN_YEAR)
            cumulative += interest
            lines.append(
                DailyLine(
                    n=n,
                    due=end,
                    date=end,
                    opening=opening,
                    payment=interest + repayments,
                    interest=interest,
                    principal=repayments - draws,
                    closing=balance,
                    cumulative_interest=cumulative,
                    draws=draws,
                    repayments=repayments,
                    days=(end - start).days + 1,
                )
            )
            start = end + ONE_DAY
    return DailySchedule(lines=tuple(lines), daily_rate=daily_rate(nominal_rate))
