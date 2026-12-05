"""Statutory holiday pay calculator (N-13-T05): lookback earnings ÷ divisor, from ``StatPayRule``.

``stat_pay(rule, holiday, earnings, …)`` → ``StatPay``: the amount of holiday pay for one employee
and one holiday, with the window, the earnings counted per kind, the divisor and the arithmetic
in words for the run panel (wireframe N-13.2, marker 4: "(5,600.00 + 0.00) ÷ 20 = 280.00").

Input: ``Earning`` — a plain value object (day earned, ``EarningKind``, amount). The pay run
(N-13-T09) will build them from posted / calculated pay-run lines; ``spread`` splits a period's
amount over the days it was earned so a pay period that straddles the window counts only its days
inside. No province is named here; the rule decides:

- the window — ``lookback_basis`` × ``lookback_length`` (``lookback_window``): whole weeks before
  the holiday's week (the week starts on ``week_starts_on``, Sunday by default — the employer's
  work week), weeks or calendar days immediately before the holiday; ``window_ending_on``
  replaces the end (Alberta lets the employer use the 4 weeks ending on the last day of the pay
  period before the holiday);
- what counts — earnings of the ``included_earnings`` kinds dated inside the window (overtime is
  in no seeded rule);
- the divisor — ``fixed`` (20 = one twentieth = 5 %, 60 for 12-week commission formulas) or
  ``days_worked``: an average day's pay, ÷ the distinct days worked in the window (+ paid days
  off when ``divisor_counts_paid_days_off``); no day worked → 0.00.

The amount is rounded half-up to the cent and is never negative (corrections in the window can't
make holiday pay negative).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from django.utils.translation import gettext as _

from .models import DivisorMethod, EarningKind, HolidayError, LookbackBasis, StatPayRule

CENT = Decimal("0.01")
ZERO = Decimal("0")
DAY = dt.timedelta(days=1)
SUNDAY = 6


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _figure(value: Decimal) -> str:
    return f"{money(value):,.2f}"


@dataclass(frozen=True, slots=True)
class Earning:
    """An amount of one kind earned on one day (``reference``: the source line, for the audit
    trail)."""

    earned_on: dt.date
    kind: str
    amount: Decimal
    reference: str = ""

    @classmethod
    def spread(
        cls,
        start: dt.date,
        end: dt.date,
        kind: str,
        amount: Decimal,
        days: Iterable[dt.date] | None = None,
        reference: str = "",
    ) -> list[Earning]:
        """``amount`` split evenly over ``days`` (default: every calendar day of ``start`` …
        ``end``) — the last day takes the rounding remainder, so the parts add up to the cent."""
        chosen = sorted(
            d for d in (days if days is not None else _calendar(start, end)) if start <= d <= end
        )
        if not chosen:
            return []
        share = money(Decimal(amount) / len(chosen))
        parts = [cls(d, kind, share, reference) for d in chosen[:-1]]
        parts.append(
            cls(chosen[-1], kind, money(Decimal(amount) - share * (len(chosen) - 1)), reference)
        )
        return parts


def _calendar(start: dt.date, end: dt.date) -> list[dt.date]:
    return [start + i * DAY for i in range((end - start).days + 1)]


@dataclass(frozen=True, slots=True)
class Window:
    start: dt.date
    end: dt.date

    def __contains__(self, day: object) -> bool:
        return isinstance(day, dt.date) and self.start <= day <= self.end


def lookback_window(
    rule: StatPayRule,
    holiday: dt.date,
    week_starts_on: int = SUNDAY,
    window_ending_on: dt.date | None = None,
) -> Window:
    """The rule's earnings window for ``holiday`` (module docstring)."""
    length = rule.lookback_length
    if rule.lookback_basis == LookbackBasis.DAYS_BEFORE_HOLIDAY:
        end = window_ending_on or holiday - DAY
        return Window(end - (length - 1) * DAY, end)
    if rule.lookback_basis == LookbackBasis.WEEKS_BEFORE_HOLIDAY_WEEK and window_ending_on is None:
        week_start = holiday - ((holiday.weekday() - week_starts_on) % 7) * DAY
        end = week_start - DAY
    else:
        end = window_ending_on or holiday - DAY
    return Window(end - (7 * length - 1) * DAY, end)


@dataclass(frozen=True, slots=True)
class StatPay:
    """One holiday's pay for one employee (module docstring). ``by_kind`` — the counted total of
    each included kind (in the rule's order); ``days_worked`` — the divisor of an average day's
    pay (``None`` for a fixed divisor); ``formula`` — the arithmetic in words."""

    rule: StatPayRule
    holiday: dt.date
    window: Window
    by_kind: dict[str, Decimal]
    total: Decimal
    divisor: Decimal
    days_worked: int | None
    amount: Decimal
    formula: str
    references: tuple[str, ...] = field(default=())


def stat_pay(
    rule: StatPayRule,
    holiday: dt.date,
    earnings: Iterable[Earning],
    worked_days: Iterable[dt.date] = (),
    paid_days_off: Iterable[dt.date] = (),
    week_starts_on: int = SUNDAY,
    window_ending_on: dt.date | None = None,
) -> StatPay:
    """Holiday pay for ``holiday`` (the day off) under ``rule`` (module docstring)."""
    window = lookback_window(rule, holiday, week_starts_on, window_ending_on)
    included = list(rule.included_earnings)
    by_kind = dict.fromkeys(included, ZERO)
    references: list[str] = []
    for earning in earnings:
        if earning.kind not in EarningKind.values:
            raise HolidayError.on(
                "earnings",
                _("Unknown kind of earnings: %(kind)s.") % {"kind": earning.kind},
                "holidays.statpay.earning_kind",
            )
        if earning.kind in by_kind and earning.earned_on in window:
            by_kind[earning.kind] += Decimal(earning.amount)
            if earning.reference:
                references.append(earning.reference)
    total = sum(by_kind.values(), ZERO)
    parts = [_figure(by_kind[kind]) for kind in included if by_kind[kind]] or [_figure(ZERO)]
    shown = parts[0] if len(parts) == 1 else "(" + " + ".join(parts) + ")"

    days_worked: int | None = None
    if rule.divisor_method == DivisorMethod.DAYS_WORKED:
        counted = set(worked_days)
        if rule.divisor_counts_paid_days_off:
            counted |= set(paid_days_off)
        days_worked = sum(1 for day in counted if day in window)
        divisor = Decimal(days_worked)
        amount = money(total / divisor) if days_worked else ZERO.quantize(CENT)
        divided_by = _("%(days)s days worked") % {"days": days_worked}
    else:
        divisor = Decimal(rule.divisor or 0)
        amount = money(total / divisor)
        divided_by = f"{divisor.normalize():f}"
    amount = max(amount, ZERO.quantize(CENT))
    return StatPay(
        rule=rule,
        holiday=holiday,
        window=window,
        by_kind=by_kind,
        total=money(total),
        divisor=divisor,
        days_worked=days_worked,
        amount=amount,
        formula=f"{shown} ÷ {divided_by} = {_figure(amount)}",
        references=tuple(references),
    )
