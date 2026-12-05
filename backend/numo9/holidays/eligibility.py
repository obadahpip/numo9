"""Statutory holiday pay eligibility (N-13-T04) — every condition comes from ``StatPayRule`` data.

``evaluate(rule, holiday, attendance)`` answers "is this employee entitled to holiday pay for
this holiday?" with a status and the reasons (each a stable code, a sentence and the day it is
about), for the run panel's Eligible / Not eligible column (wireframe N-13.2, marker 3). No
province is named in this module: a condition applies when the rule's parameter is set.

``Attendance`` is the input — a plain value object, so the pay run (N-13-T09), the timesheets
(J-02) or a test can build it:

- ``hire_date`` / ``termination_date`` — employed on the holiday;
- ``scheduled_days`` — the days the employee was scheduled to work (the holiday itself when they
  were scheduled on it); ``scheduled_work_days`` builds a Monday–Friday schedule without the
  statutory days off;
- ``worked_days`` — days actually worked (``worked_days_from_timesheets`` reads approved J-02
  time); ``paid_days_off`` — paid vacation, paid leave and other holidays;
- ``excused_days`` — absent with reasonable cause, the employer's consent, or told not to report;
- ``as_of`` — the last day attendance is known: a first scheduled day after the holiday later
  than this makes the answer ``pending`` (a run calculated before that day), never a guess.

Conditions, in order (all failing ones are reported):

1. employed on the holiday (``holidays.statpay.not_employed``);
2. ``min_days_employed`` calendar days employed before it (``holidays.statpay.service``);
3. ``qualifying_days`` worked (+ paid days off when ``qualifying_counts_paid_days_off``) in the
   ``qualifying_window_days`` before it (``holidays.statpay.qualifying``);
4. ``regular_day_weeks`` of ``regular_day_window_weeks``: worked on the holiday's weekday often
   enough for it to be a regular work day (``holidays.statpay.not_regular_day``);
5. ``requires_adjacent_days``: worked, or excused on, the last scheduled day before and the first
   scheduled day after (``holidays.statpay.absent_before`` / ``.absent_after``, or
   ``.after_pending``);
6. ``forfeit_on_no_show``: scheduled on the holiday and absent without excuse
   (``holidays.statpay.no_show``).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from django.db import models
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.tenancy.context import current_org, org_context

from .models import StatPayRule
from .services import MONDAY_TO_FRIDAY, days_off_between

if TYPE_CHECKING:
    from numo9.tenancy.models import Organisation

DAY = dt.timedelta(days=1)
WEEK = dt.timedelta(days=7)


class EligibilityStatus(models.TextChoices):
    ELIGIBLE = "eligible", gettext_lazy("Eligible")
    NOT_ELIGIBLE = "not_eligible", gettext_lazy("Not eligible")
    PENDING = "pending", gettext_lazy("Waiting for the first day after")


@dataclass(frozen=True, slots=True)
class Attendance:
    """What the evaluator knows about one employee around one holiday (module docstring)."""

    hire_date: dt.date
    termination_date: dt.date | None = None
    scheduled_days: frozenset[dt.date] = field(default_factory=frozenset)
    worked_days: frozenset[dt.date] = field(default_factory=frozenset)
    paid_days_off: frozenset[dt.date] = field(default_factory=frozenset)
    excused_days: frozenset[dt.date] = field(default_factory=frozenset)
    as_of: dt.date | None = None

    def worked_or_paid(self, counts_paid: bool) -> frozenset[dt.date]:
        return self.worked_days | self.paid_days_off if counts_paid else self.worked_days

    def present_or_excused(self, day: dt.date) -> bool:
        return day in self.worked_days or day in self.excused_days


@dataclass(frozen=True, slots=True)
class Reason:
    code: str
    message: str
    day: dt.date | None = None


@dataclass(frozen=True, slots=True)
class Eligibility:
    """The answer for one employee and one holiday: ``status``, ``reasons`` (empty when eligible),
    whether the holiday is a regular work day (``None`` when the rule has no such test) and
    whether the employee worked it (premium, N-13-T06)."""

    status: str
    holiday: dt.date
    rule: StatPayRule
    reasons: tuple[Reason, ...] = ()
    regular_work_day: bool | None = None
    worked_on_holiday: bool = False

    @property
    def eligible(self) -> bool:
        return self.status == EligibilityStatus.ELIGIBLE

    @property
    def codes(self) -> list[str]:
        return [reason.code for reason in self.reasons]


def _days_in(days: Iterable[dt.date], start: dt.date, end: dt.date) -> int:
    return sum(1 for day in days if start <= day <= end)


def _regular_work_day(rule: StatPayRule, holiday: dt.date, attendance: Attendance) -> bool | None:
    if rule.regular_day_weeks is None or rule.regular_day_window_weeks is None:
        return None
    weeks = sum(
        1
        for k in range(1, rule.regular_day_window_weeks + 1)
        if holiday - k * WEEK in attendance.worked_days
    )
    return weeks >= rule.regular_day_weeks


def evaluate(rule: StatPayRule, holiday: dt.date, attendance: Attendance) -> Eligibility:
    """Whether the employee is entitled to holiday pay for ``holiday`` (the day off: the observed
    day for a weekend holiday) under ``rule`` (module docstring)."""
    failed: list[Reason] = []
    pending: list[Reason] = []
    a = attendance

    if a.hire_date > holiday or (a.termination_date is not None and a.termination_date < holiday):
        failed.append(
            Reason(
                "holidays.statpay.not_employed",
                _("Not employed on the holiday (%(day)s).") % {"day": holiday.isoformat()},
                holiday,
            )
        )
    employed_days = (holiday - a.hire_date).days
    if rule.min_days_employed and employed_days < rule.min_days_employed:
        failed.append(
            Reason(
                "holidays.statpay.service",
                _("Employed %(days)s days before the holiday; the rule needs %(needed)s.")
                % {"days": max(employed_days, 0), "needed": rule.min_days_employed},
            )
        )
    if rule.qualifying_days is not None and rule.qualifying_window_days is not None:
        start = holiday - rule.qualifying_window_days * DAY
        counted = _days_in(
            a.worked_or_paid(rule.qualifying_counts_paid_days_off), start, holiday - DAY
        )
        if counted < rule.qualifying_days:
            failed.append(
                Reason(
                    "holidays.statpay.qualifying",
                    _(
                        "%(counted)s of the %(window)s days before the holiday worked or paid; "
                        "the rule needs %(needed)s."
                    )
                    % {
                        "counted": counted,
                        "window": rule.qualifying_window_days,
                        "needed": rule.qualifying_days,
                    },
                )
            )
    worked_on_holiday = holiday in a.worked_days
    regular = _regular_work_day(rule, holiday, a)
    if regular is False:
        failed.append(
            Reason(
                "holidays.statpay.not_regular_day",
                _(
                    "Not a regular work day: worked on that weekday in fewer than %(weeks)s of "
                    "the %(window)s weeks before."
                )
                % {"weeks": rule.regular_day_weeks, "window": rule.regular_day_window_weeks},
                holiday,
            )
        )
    if rule.requires_adjacent_days:
        before = max((d for d in a.scheduled_days if d < holiday), default=None)
        if before is not None and not a.present_or_excused(before):
            failed.append(
                Reason(
                    "holidays.statpay.absent_before",
                    _("Absent without reason on %(day)s, the last scheduled day before.")
                    % {"day": before.isoformat()},
                    before,
                )
            )
        after = min((d for d in a.scheduled_days if d > holiday), default=None)
        if after is None or (
            not a.present_or_excused(after) and a.as_of is not None and after > a.as_of
        ):
            pending.append(
                Reason(
                    "holidays.statpay.after_pending",
                    _("The first scheduled day after the holiday hasn't happened yet."),
                    after,
                )
            )
        elif not a.present_or_excused(after):
            failed.append(
                Reason(
                    "holidays.statpay.absent_after",
                    _("Absent without reason on %(day)s, the first scheduled day after.")
                    % {"day": after.isoformat()},
                    after,
                )
            )
    if (
        rule.forfeit_on_no_show
        and holiday in a.scheduled_days
        and not a.present_or_excused(holiday)
    ):
        failed.append(
            Reason(
                "holidays.statpay.no_show",
                _("Scheduled to work the holiday and absent without reason."),
                holiday,
            )
        )

    if failed:
        status, reasons = EligibilityStatus.NOT_ELIGIBLE, (*failed, *pending)
    elif pending:
        status, reasons = EligibilityStatus.PENDING, tuple(pending)
    else:
        status, reasons = EligibilityStatus.ELIGIBLE, ()
    return Eligibility(
        status=status,
        holiday=holiday,
        rule=rule,
        reasons=tuple(reasons),
        regular_work_day=regular,
        worked_on_holiday=worked_on_holiday,
    )


# ---- attendance sources ----------------------------------------------------------------------


def scheduled_work_days(
    start: dt.date,
    end: dt.date,
    jurisdiction: str,
    organisation: Organisation | None = None,
    work_week: Iterable[int] = MONDAY_TO_FRIDAY,
) -> frozenset[dt.date]:
    """A regular schedule: the ``work_week`` days in ``start`` … ``end`` that are not statutory
    holidays or observed days off (N-13-T02 calendar) — for salaried employees without a shift
    schedule. A holiday the employee is scheduled to work is added by the caller."""
    week = frozenset(work_week)
    off = days_off_between(start, end, jurisdiction, organisation)
    days, day = set(), start
    while day <= end:
        if day.weekday() in week and day not in off:
            days.add(day)
        day += DAY
    return frozenset(days)


def worked_days_from_timesheets(
    user: Any, start: dt.date, end: dt.date, organisation: Organisation | None = None
) -> frozenset[dt.date]:
    """The days in ``start`` … ``end`` with approved (or billed) J-02 time for ``user``.

    Integration seam: a ``Worker`` has no user link yet (M-01) — the run integration (N-13-T09)
    passes the worker's user once that link exists."""
    from numo9.timesheets.models import RECORDED_STATUSES, TimeEntry

    org = organisation if organisation is not None else current_org()
    with org_context(org):
        days = (
            TimeEntry.objects.filter(
                user=user,
                date__gte=start,
                date__lte=end,
                status__in=RECORDED_STATUSES,
                minutes__gt=0,
            )
            .values_list("date", flat=True)
            .distinct()
        )
        return frozenset(days)
