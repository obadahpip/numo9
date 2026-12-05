"""Pay periods of a schedule (N-02-T03): dates from ``dateutil.rrule``, the pay date moved off
weekends and statutory holidays (N-13 calendar), and the 27-pay-date year flagged.

A ``PaySchedule`` stores no periods: they are computed from its anchor (the first day of one
period) and repeat both ways from it:

- weekly / bi-weekly — every 7 / 14 days (``rrule(WEEKLY, interval=1|2)``);
- semi-monthly — the 1st–15th and the 16th–month end (``rrule(MONTHLY, bymonthday=(1, 16))``);
- monthly — from the anchor's day of the month (1–28) to the day before it next month.

A period ends the day before the next one starts: **no gaps, no overlaps** (property-tested).

**Pay date** = the period's last day + the schedule's offset (``nominal_pay_date``), then the
holiday rule: on a Saturday, Sunday or statutory holiday / observed day off of the schedule's
jurisdiction (``holiday_jurisdiction``, else the organisation's province) it moves to the previous
business day (default) or the next one; rule "none" keeps it. A year without a holiday calendar is
never read as "no holidays": weekends are still skipped and the period says
``calendar_missing`` (the screens name it).

**Pay periods in a year** — counted by **pay date** (the year income is received, T4127): a
bi-weekly schedule has 27 pay dates in some years (52 weekly: 53). Each period carries
``number`` (its pay date's rank in the year) and ``pay_dates_in_year``; the pay dates beyond the
schedule's P (26 / 52 / 24 / 12) are ``extra``. Annualisation keeps P = 26 (T4127) — the flag is
for the screens and the statutory engine (N-04), never a change of P.

API: ``period_containing(schedule, day)``, ``periods_between(schedule, start, end)`` (periods
overlapping the range), ``periods_paid_in(schedule, year)``, ``upcoming(schedule, today, count)``
(the next pay dates on or after ``today``), ``year_has_extra_period``. ``days_off`` may be passed
(a ``day -> bool`` for holidays) to compute without the database.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

from dateutil.relativedelta import relativedelta
from dateutil.rrule import MONTHLY, WEEKLY, rrule

from .models import HolidayRule, PayFrequency, PaySchedule

DAY = dt.timedelta(days=1)
#: ``days_off(day) -> bool`` — a statutory holiday or observed day off.
DaysOff = Callable[[dt.date], bool]


@dataclass(frozen=True)
class PayPeriod:
    start: dt.date
    end: dt.date
    nominal_pay_date: dt.date
    pay_date: dt.date
    #: Why the pay date moved: "" (it didn't), "weekend" or "holiday" (the first day it left).
    moved_because: str = ""
    holiday: str = ""
    calendar_missing: bool = False
    number: int = 0
    pay_dates_in_year: int = 0
    periods_per_year: int = 0

    @property
    def adjusted(self) -> bool:
        return self.pay_date != self.nominal_pay_date

    @property
    def extra(self) -> bool:
        """A pay date beyond P in its year (the 27th bi-weekly, the 53rd weekly)."""
        return bool(self.periods_per_year) and self.number > self.periods_per_year

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def as_dict(self) -> dict[str, Any]:
        body = asdict(self)
        for key in ("start", "end", "nominal_pay_date", "pay_date"):
            body[key] = body[key].isoformat()
        body.update(adjusted=self.adjusted, extra=self.extra, days=self.days)
        return body


# ---- period dates ---------------------------------------------------------------------------


def _step_days(schedule: PaySchedule) -> int | None:
    if schedule.frequency == PayFrequency.WEEKLY:
        return 7
    if schedule.frequency == PayFrequency.BIWEEKLY:
        return 14
    return None


def _first_start_on_or_before(schedule: PaySchedule, day: dt.date) -> dt.date:
    """The start of the period containing ``day``."""
    anchor = schedule.anchor_date
    step = _step_days(schedule)
    if step is not None:
        return anchor + dt.timedelta(days=((day - anchor).days // step) * step)
    if schedule.frequency == PayFrequency.SEMI_MONTHLY:
        return day.replace(day=16 if day.day >= 16 else 1)
    # monthly: the anchor's day of this month or of the previous one
    this_month = day.replace(day=anchor.day)
    return this_month if this_month <= day else this_month - relativedelta(months=1)


def _starts(schedule: PaySchedule, first: dt.date, count: int) -> list[dt.date]:
    """``count`` successive period starts from ``first`` (a period start), by rrule."""
    begin = dt.datetime.combine(first, dt.time())
    if schedule.frequency in (PayFrequency.WEEKLY, PayFrequency.BIWEEKLY):
        rule = rrule(
            WEEKLY,
            interval=2 if schedule.frequency == PayFrequency.BIWEEKLY else 1,
            dtstart=begin,
            count=count,
        )
    elif schedule.frequency == PayFrequency.SEMI_MONTHLY:
        rule = rrule(MONTHLY, bymonthday=(1, 16), dtstart=begin, count=count)
    else:
        rule = rrule(MONTHLY, bymonthday=schedule.anchor_date.day, dtstart=begin, count=count)
    return [moment.date() for moment in rule]


def _windows(schedule: PaySchedule, first: dt.date, count: int) -> list[tuple[dt.date, dt.date]]:
    starts = _starts(schedule, first, count + 1)
    return [(starts[i], starts[i + 1] - DAY) for i in range(count)]


# ---- pay date --------------------------------------------------------------------------------


def jurisdiction_of(schedule: PaySchedule) -> str:
    """Whose statutory holidays move the pay date: the schedule's, else the organisation's
    province (its physical address, then mailing); empty when unknown."""
    if schedule.holiday_jurisdiction:
        return schedule.holiday_jurisdiction
    from numo9.orgsettings.models import OrganisationSettings
    from numo9.tenancy.context import org_context

    with org_context(schedule.organisation):
        found = (
            OrganisationSettings.objects.filter(organisation_id=schedule.organisation_id)
            .values_list("physical_province", "mailing_province")
            .first()
        )
    if not found:
        return ""
    return found[0] or found[1] or ""


@dataclass
class _Calendar:
    """Holiday lookups for one schedule, one year read at a time (cached)."""

    schedule: PaySchedule
    days_off: DaysOff | None = None

    def __post_init__(self) -> None:
        self._years: dict[int, dict[dt.date, str] | None] = {}
        self._jurisdiction: str | None = None
        self.paid: dict[int, list[PayPeriod]] = {}

    def _year(self, year: int) -> dict[dt.date, str] | None:
        if year not in self._years:
            from numo9.holidays.services import HolidayCalendarMissing, holidays_in_year

            if self._jurisdiction is None:
                self._jurisdiction = jurisdiction_of(self.schedule)
            if not self._jurisdiction:
                self._years[year] = None
            else:
                try:
                    found = holidays_in_year(self._jurisdiction, year, self.schedule.organisation)
                except HolidayCalendarMissing:
                    self._years[year] = None
                else:
                    self._years[year] = {day: h.name for h in found for day in sorted(h.days_off)}
        return self._years[year]

    def holiday(self, day: dt.date) -> tuple[str | None, bool]:
        """(holiday name or None, calendar missing)."""
        if self.days_off is not None:
            return ("holiday" if self.days_off(day) else None), False
        days = self._year(day.year)
        if days is None:
            return None, True
        return days.get(day), False


def _adjust(
    schedule: PaySchedule, nominal: dt.date, calendar: _Calendar
) -> tuple[dt.date, str, str, bool]:
    """(pay date, moved because, holiday name, calendar missing)."""
    if schedule.holiday_rule == HolidayRule.NONE:
        return nominal, "", "", False
    step = -DAY if schedule.holiday_rule == HolidayRule.PREVIOUS_BUSINESS_DAY else DAY
    day, because, name, missing = nominal, "", "", False
    for _guard in range(31):
        holiday, absent = calendar.holiday(day)
        missing = missing or absent
        if day.weekday() >= 5:
            because = because or "weekend"
        elif holiday:
            because = because or "holiday"
            name = name or holiday
        else:
            return day, because, name, missing
        day += step
    raise RuntimeError("No business day within a month of the pay date.")  # pragma: no cover


def pay_date_for(
    schedule: PaySchedule, period_end: dt.date, *, days_off: DaysOff | None = None
) -> dt.date:
    """The period's pay date after the holiday rule."""
    return _adjust(schedule, schedule.nominal_pay_date(period_end), _Calendar(schedule, days_off))[
        0
    ]


# ---- periods -----------------------------------------------------------------------------------


def _build(
    schedule: PaySchedule,
    windows: list[tuple[dt.date, dt.date]],
    calendar: _Calendar,
    number_years: bool = True,
) -> list[PayPeriod]:
    out: list[PayPeriod] = []
    for start, end in windows:
        nominal = schedule.nominal_pay_date(end)
        pay, because, name, missing = _adjust(schedule, nominal, calendar)
        out.append(
            PayPeriod(
                start=start,
                end=end,
                nominal_pay_date=nominal,
                pay_date=pay,
                moved_because=because,
                holiday=name,
                calendar_missing=missing,
                periods_per_year=schedule.periods_per_year,
            )
        )
    if not number_years:
        return out
    return [_numbered(schedule, p, calendar) for p in out]


def _paid_in(schedule: PaySchedule, year: int, calendar: _Calendar) -> list[PayPeriod]:
    """Every period whose (adjusted) pay date falls in ``year``, in order, not numbered."""
    # Pay dates sit within [end − 7 − 31, end + 31 + 31] of their period: scan a wide window.
    since = dt.date(year, 1, 1) - dt.timedelta(days=80)
    first = _first_start_on_or_before(schedule, since)
    count = schedule.periods_per_year + schedule.periods_per_year // 3 + 4  # ~16 months
    candidates = _build(schedule, _windows(schedule, first, count), calendar, number_years=False)
    return [p for p in candidates if p.pay_date.year == year]


def _numbered(schedule: PaySchedule, period: PayPeriod, calendar: _Calendar) -> PayPeriod:
    year = _year_of(calendar, schedule, period.pay_date.year)
    number = next(i for i, p in enumerate(year, start=1) if p.start == period.start)
    return PayPeriod(
        **{
            **{k: getattr(period, k) for k in period.__dataclass_fields__},
            "number": number,
            "pay_dates_in_year": len(year),
        }
    )


def _year_of(calendar: _Calendar, schedule: PaySchedule, year: int) -> list[PayPeriod]:
    if year not in calendar.paid:
        calendar.paid[year] = _paid_in(schedule, year, calendar)
    return calendar.paid[year]


def period_containing(
    schedule: PaySchedule, day: dt.date, *, days_off: DaysOff | None = None
) -> PayPeriod:
    calendar = _Calendar(schedule, days_off)
    return _build(
        schedule, _windows(schedule, _first_start_on_or_before(schedule, day), 1), calendar
    )[0]


def periods_between(
    schedule: PaySchedule, start: dt.date, end: dt.date, *, days_off: DaysOff | None = None
) -> list[PayPeriod]:
    """Every period overlapping ``start`` … ``end`` (both included), in order."""
    if end < start:
        return []
    calendar = _Calendar(schedule, days_off)
    first = _first_start_on_or_before(schedule, start)
    windows: list[tuple[dt.date, dt.date]] = []
    cursor = first
    while cursor <= end:
        batch = _windows(schedule, cursor, 32)
        windows += [w for w in batch if w[0] <= end]
        cursor = batch[-1][1] + DAY
    return _build(schedule, windows, calendar)


def periods_paid_in(
    schedule: PaySchedule, year: int, *, days_off: DaysOff | None = None
) -> list[PayPeriod]:
    """The periods whose pay date falls in ``year`` (26 or 27 bi-weekly), numbered."""
    calendar = _Calendar(schedule, days_off)
    paid = _year_of(calendar, schedule, year)
    return [
        PayPeriod(
            **{
                **{k: getattr(p, k) for k in p.__dataclass_fields__},
                "number": i,
                "pay_dates_in_year": len(paid),
            }
        )
        for i, p in enumerate(paid, start=1)
    ]


def year_has_extra_period(
    schedule: PaySchedule, year: int, *, days_off: DaysOff | None = None
) -> bool:
    """``year`` has more pay dates than P (27 bi-weekly, 53 weekly…)."""
    return len(periods_paid_in(schedule, year, days_off=days_off)) > schedule.periods_per_year


def upcoming(
    schedule: PaySchedule,
    today: dt.date,
    count: int = 6,
    *,
    days_off: DaysOff | None = None,
) -> list[PayPeriod]:
    """The next ``count`` periods paid on or after ``today`` (the settings preview)."""
    calendar = _Calendar(schedule, days_off)
    first = _first_start_on_or_before(schedule, today - dt.timedelta(days=70))
    candidates = _build(
        schedule, _windows(schedule, first, count + 12), calendar, number_years=False
    )
    chosen = [p for p in candidates if p.pay_date >= today][:count]
    return [_numbered(schedule, p, calendar) for p in chosen]
