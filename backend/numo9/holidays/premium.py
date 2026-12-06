"""Premium pay for hours worked on a statutory holiday (N-13-T06) — multipliers and the
substitute-day option from ``StatPayRule`` data.

``holiday_premium(rule, hours, regular_rate, holiday_pay, eligible, substitute_day=False)`` →
``HolidayPremium``, the two stub lines of wireframe N-13.2 (marker 5, 7): "Holiday premium" (the
hours worked on the holiday at the rule's multiplier) and "Statutory holiday pay" (the
``stat_pay`` amount, N-13-T05):

- **eligible, premium** — hours × regular rate × ``premium_multiplier``; above
  ``premium_hours_cap`` hours, × ``premium_multiplier_after_cap`` (BC: 1.5× for 12 h, 2× after),
  plus the holiday pay now (Ontario: 8 h × 25.00 × 1.5 = 300.00 + the holiday pay);
- **eligible, substitute day** (only where ``substitute_day_allowed``; refused otherwise with
  ``holidays.statpay.substitute_not_allowed``) — hours × rate × ``substitute_multiplier``
  (straight time), no holiday pay now: it is owed on the substitute day off
  (``substitute_day_pay``);
- **not eligible** — hours × rate × ``ineligible_multiplier`` (Ontario 1.5×, BC regular pay),
  no holiday pay; a substitute day makes no sense there
  (``holidays.statpay.substitute_ineligible``).

Hours and rate can't be negative (``holidays.statpay.hours`` / ``.rate``); amounts are rounded
half-up to the cent per line. ``holiday_pay_for`` runs the whole chain for one employee and one
holiday — eligibility (N-13-T04), the amount (N-13-T05) and the premium — the seam the pay-run
integration (N-13-T09) calls. A ``pending`` eligibility (the first day after hasn't happened yet)
pays no holiday pay yet and premium at the not-eligible rate: the run recalculates once the day
is known.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from django.utils.translation import gettext as _

from .eligibility import Attendance, Eligibility, evaluate
from .models import HolidayError, StatPayRule
from .statpay import SUNDAY, ZERO, Earning, StatPay, money, stat_pay


@dataclass(frozen=True, slots=True)
class HolidayPremium:
    """The pay for one employee and one holiday besides the hours of other days (module
    docstring). ``premium`` — the "Holiday premium" line (all hours worked on the holiday at
    their multiplier); ``holiday_pay`` — the "Statutory holiday pay" line paid now;
    ``substitute_day_pay`` — holiday pay owed on the substitute day off."""

    rule: StatPayRule
    hours: Decimal
    regular_rate: Decimal
    eligible: bool
    substitute_day: bool
    multiplier: Decimal
    hours_at_multiplier: Decimal
    hours_after_cap: Decimal
    multiplier_after_cap: Decimal | None
    premium: Decimal
    holiday_pay: Decimal
    substitute_day_pay: Decimal
    formula: str

    @property
    def total(self) -> Decimal:
        """Paid in this run: the premium and the holiday pay (not the substitute day's pay)."""
        return self.premium + self.holiday_pay


def _figure(value: Decimal) -> str:
    return f"{money(value):,.2f}"


def _x(value: Decimal) -> str:
    return f"{Decimal(value).normalize():f}"


def holiday_premium(
    rule: StatPayRule,
    hours: Decimal,
    regular_rate: Decimal,
    holiday_pay: Decimal,
    eligible: bool,
    substitute_day: bool = False,
) -> HolidayPremium:
    """Premium and holiday pay for ``hours`` worked on a holiday (module docstring)."""
    hours, regular_rate, holiday_pay = Decimal(hours), Decimal(regular_rate), Decimal(holiday_pay)
    if hours < 0:
        raise HolidayError.on(
            "hours", _("Hours worked can't be negative."), "holidays.statpay.hours"
        )
    if regular_rate < 0:
        raise HolidayError.on(
            "regular_rate", _("The regular rate can't be negative."), "holidays.statpay.rate"
        )
    if substitute_day and not eligible:
        raise HolidayError.on(
            "substitute_day",
            _("Only an employee entitled to holiday pay can get a substitute day off."),
            "holidays.statpay.substitute_ineligible",
        )
    if substitute_day and not rule.substitute_day_allowed:
        raise HolidayError.on(
            "substitute_day",
            _("This province's rule doesn't allow a substitute day instead of premium pay."),
            "holidays.statpay.substitute_not_allowed",
        )

    after_multiplier: Decimal | None = None
    if substitute_day:
        multiplier = rule.substitute_multiplier
    elif eligible:
        multiplier = rule.premium_multiplier
        after_multiplier = rule.premium_multiplier_after_cap
    else:
        multiplier = rule.ineligible_multiplier
    cap = rule.premium_hours_cap if after_multiplier is not None else None
    at_multiplier = min(hours, cap) if cap is not None else hours
    after_cap = hours - at_multiplier
    premium = money(at_multiplier * regular_rate * multiplier)
    formula = f"{_x(at_multiplier)} h × {_figure(regular_rate)} × {_x(multiplier)}"
    if after_cap and after_multiplier is not None:
        premium += money(after_cap * regular_rate * after_multiplier)
        formula += f" + {_x(after_cap)} h × {_figure(regular_rate)} × {_x(after_multiplier)}"
    formula += f" = {_figure(premium)}"

    paid_now = money(holiday_pay if eligible and not substitute_day else ZERO)
    owed = money(holiday_pay if eligible and substitute_day else ZERO)
    if paid_now:
        formula += " " + _("+ holiday pay %(amount)s") % {"amount": _figure(paid_now)}
    if owed:
        formula += " " + _("(holiday pay %(amount)s on the substitute day)") % {
            "amount": _figure(owed)
        }
    return HolidayPremium(
        rule=rule,
        hours=hours,
        regular_rate=regular_rate,
        eligible=eligible,
        substitute_day=substitute_day,
        multiplier=multiplier,
        hours_at_multiplier=at_multiplier,
        hours_after_cap=after_cap,
        multiplier_after_cap=after_multiplier if after_cap else None,
        premium=premium,
        holiday_pay=paid_now,
        substitute_day_pay=owed,
        formula=formula,
    )


@dataclass(frozen=True, slots=True)
class HolidayPay:
    """Eligibility, amount and premium for one employee and one holiday (``holiday_pay_for``)."""

    eligibility: Eligibility
    stat_pay: StatPay
    premium: HolidayPremium

    @property
    def total(self) -> Decimal:
        return self.premium.total


def holiday_pay_for(
    rule: StatPayRule,
    holiday: dt.date,
    attendance: Attendance,
    earnings: Iterable[Earning],
    hours_worked: Decimal = ZERO,
    regular_rate: Decimal = ZERO,
    substitute_day: bool = False,
    week_starts_on: int = SUNDAY,
    window_ending_on: dt.date | None = None,
) -> HolidayPay:
    """The whole chain for one employee and one holiday (module docstring) — the pay-run seam."""
    eligibility = evaluate(rule, holiday, attendance)
    amount = stat_pay(
        rule,
        holiday,
        earnings,
        worked_days=attendance.worked_days,
        paid_days_off=attendance.paid_days_off,
        week_starts_on=week_starts_on,
        window_ending_on=window_ending_on,
    )
    premium = holiday_premium(
        rule,
        hours_worked,
        regular_rate,
        amount.amount,
        eligibility.eligible,
        substitute_day=substitute_day,
    )
    return HolidayPay(eligibility, amount, premium)
