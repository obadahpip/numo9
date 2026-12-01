"""Schedule summary (FN-02-T09): the figures of the summary tiles and the loan's reports.

``summarise(lines, as_of=…, payment=…, fiscal_year_end=(month, day), fees=…)`` reads any schedule
lines (a generated ``Schedule``'s, a stored version's or a line of credit's) and returns:

- ``payment`` — the regular payment (the schedule's headline; ``None`` for a line of credit);
- ``count`` — the number of payments; ``final_payment``; ``payoff_date`` — the last payment's date
  when it clears the balance (``None`` while a balance stays, e.g. a line of credit);
- ``total_interest`` over the whole schedule, ``total_paid`` (Σ payments) and ``total_cost`` =
  ``total_paid`` + the expensed ``fees`` (capitalised fees are already in the principal);
- ``interest_ytd_calendar`` — interest of the lines dated 1 January … ``as_of``;
  ``interest_ytd_fiscal`` — from the day after the last fiscal year end before ``as_of``
  (``fiscal_year_end`` is the organisation's year-end month and day; 29 February is the last day
  of February in a common year);
- ``interest_remaining`` — interest of the lines dated after ``as_of``; ``remaining_payments``;
  ``balance`` — the closing balance of the last line dated on or before ``as_of`` (the opening
  balance before the first payment); ``next_payment_date`` / ``next_payment`` — the first line
  dated after ``as_of``.

A payment dated ``as_of`` itself counts as made (it is in the YTD figures, not in the remaining).
"""

from __future__ import annotations

import calendar
import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from numo9.finance.schedule.terms import ZERO, ScheduleLine


@dataclass(frozen=True)
class ScheduleSummary:
    as_of: dt.date
    payment: Decimal | None
    count: int
    final_payment: Decimal | None
    payoff_date: dt.date | None
    total_interest: Decimal
    total_principal: Decimal
    total_paid: Decimal
    total_cost: Decimal
    fiscal_year_start: dt.date
    interest_ytd_calendar: Decimal
    interest_ytd_fiscal: Decimal
    interest_remaining: Decimal
    remaining_payments: int
    balance: Decimal
    next_payment_date: dt.date | None
    next_payment: Decimal | None


def _clipped(year: int, month: int, day: int) -> dt.date:
    return dt.date(year, month, min(day, calendar.monthrange(year, month)[1]))


def fiscal_year_start(as_of: dt.date, fiscal_year_end: tuple[int, int] = (12, 31)) -> dt.date:
    """The first day of the fiscal year ``as_of`` falls in."""
    month, day = fiscal_year_end
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        raise ValueError(f"{fiscal_year_end!r} is not a fiscal year end (month, day).")
    end = _clipped(as_of.year, month, day)
    if end >= as_of:
        end = _clipped(as_of.year - 1, month, day)
    return end + dt.timedelta(days=1)


def summarise(
    lines: Sequence[ScheduleLine],
    *,
    as_of: dt.date,
    payment: Decimal | None = None,
    fiscal_year_end: tuple[int, int] = (12, 31),
    fees: Decimal = ZERO,
) -> ScheduleSummary:
    """The summary of ``lines`` on ``as_of`` (see the module docstring)."""
    calendar_start = dt.date(as_of.year, 1, 1)
    fiscal_start = fiscal_year_start(as_of, fiscal_year_end)
    total_interest = sum((ln.interest for ln in lines), ZERO)
    total_paid = sum((ln.payment for ln in lines), ZERO)
    made = [ln for ln in lines if ln.date <= as_of]
    ahead = [ln for ln in lines if ln.date > as_of]
    last = lines[-1] if lines else None
    if made:
        balance = made[-1].closing
    elif lines:
        balance = lines[0].opening
    else:
        balance = ZERO
    return ScheduleSummary(
        as_of=as_of,
        payment=payment,
        count=len(lines),
        final_payment=last.payment if last else None,
        payoff_date=last.date if last is not None and last.closing == ZERO else None,
        total_interest=total_interest,
        total_principal=sum((ln.principal for ln in lines), ZERO),
        total_paid=total_paid,
        total_cost=total_paid + fees,
        fiscal_year_start=fiscal_start,
        interest_ytd_calendar=sum((ln.interest for ln in made if ln.date >= calendar_start), ZERO),
        interest_ytd_fiscal=sum((ln.interest for ln in made if ln.date >= fiscal_start), ZERO),
        interest_remaining=sum((ln.interest for ln in ahead), ZERO),
        remaining_payments=len(ahead),
        balance=balance,
        next_payment_date=ahead[0].date if ahead else None,
        next_payment=ahead[0].payment if ahead else None,
    )
