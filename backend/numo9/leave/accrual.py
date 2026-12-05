"""Leave accrual (M-03-T05): years of service, the entitlement on a day, and the accruals.

**Years of service** (``years_of_service(worker, day, keep_service=…)``) — completed years from the
start of service to ``day``, counted from the worker's employment periods (M-01-T06):

- by default, service restarts at the latest hire (``EmploymentPeriod`` started on or before the
  day): a rehire resets it;
- with the policy's ``keep_service_on_rehire``, every period worked counts — the days of all
  periods are added up, so a gap between two periods moves the anniversary by the gap;
- a terminated period counts up to its end; no period yet → the hire date on the worker.

The anniversary of N years is the same day N years later (29 February → 1 March).

**Entitlement** (``entitlement(policy, worker, day)``) — what the policy gives that day:

- the employment-standards rule of the policy's jurisdiction for the years of service
  (``ProvincialLeaveRule``, M-03-T02): vacation % (and weeks), or days per year;
- ``follows_rule`` policies take the rule as is; others take their own rate / days, but **never
  less than the rule** when the policy names a jurisdiction (a policy may be more generous than
  the minimum, never meaner).

**Accruals** (entries of the M-03-T04 ledger, ``kind = accrual``):

- ``accrue_period`` — *each pay period, a percentage of earnings*: the period's hours worked ×
  the vacation % become hours of leave, and the period's earnings × the % the vacation pay in
  dollars (``amount``; vacationable earnings and payout are N-13-T07); *per hour worked*: hours
  worked × the policy's hours of leave per hour. The rate is the one in force on the **period's
  last day** — so an Ontario employee's accrual moves from 4 % to 6 % with the first period
  ending on or after their 5th anniversary. Posted once per ``source_key`` (default
  ``accrual:<period start>:<period end>``; a pay run passes its own);
- ``grant_year`` — *yearly grant*: the year's days on 1 January (or on the hire day for someone
  hired during the year), once per year (``grant:<year>``).

Which policies apply to a worker (``policies_for``): active policies of the organisation, for
employees (contractors get none), whose jurisdiction is empty (organisation-wide), federal (a
federally regulated employer: everyone) or the worker's province of employment that day.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from .ledger import HOUR_PLACES, ZERO, Posted, post
from .models import (
    FEDERAL,
    AccrualMethod,
    EntryKind,
    LeaveError,
    LeavePolicy,
    LeaveType,
    ProvincialLeaveRule,
    rule_for,
)

HUNDRED = Decimal("100")
WORK_DAYS_IN_A_WEEK = Decimal("5")


# ---- years of service ------------------------------------------------------------------------


def completed_years(start: dt.date, day: dt.date) -> int:
    """Whole years from ``start`` to ``day`` (0 before the first anniversary)."""
    if day < start:
        return 0
    return day.year - start.year - ((day.month, day.day) < (start.month, start.day))


def anniversary(start: dt.date, years: int) -> dt.date:
    """``start`` + ``years`` years (29 February → 1 March in a common year)."""
    try:
        return start.replace(year=start.year + years)
    except ValueError:
        return dt.date(start.year + years, 3, 1)


def _service(worker: Any, day: dt.date, keep_service: bool) -> tuple[dt.date, dt.date] | None:
    """(start of service, last day of service up to ``day``) — module docstring."""
    from numo9.people.models import EmploymentPeriod

    periods = list(
        EmploymentPeriod.objects.filter(worker=worker, start_date__lte=day).order_by("start_date")
    )
    if not periods:
        return (worker.hire_date, day) if worker.hire_date <= day else None
    last_end = periods[-1].end_date
    reference = min(day, last_end) if last_end is not None else day
    if not keep_service:
        return periods[-1].start_date, reference
    served = sum(
        ((min(p.end_date, reference) if p.end_date else reference) - p.start_date).days + 1
        for p in periods
    )
    return reference - dt.timedelta(days=served - 1), reference


def service_start(worker: Any, day: dt.date, *, keep_service: bool = False) -> dt.date | None:
    """The day service is counted from for ``day`` (module docstring); None before the hire."""
    found = _service(worker, day, keep_service)
    return found[0] if found else None


def years_of_service(worker: Any, day: dt.date, *, keep_service: bool = False) -> int:
    found = _service(worker, day, keep_service)
    return completed_years(*found) if found else 0


# ---- entitlement -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Entitlement:
    """What a policy gives a worker on a day. ``pct`` — % of earnings (and of hours worked) each
    period; ``per_hour`` — hours of leave per hour worked; ``annual_days`` — days granted a year."""

    years: int
    rule: ProvincialLeaveRule | None
    pct: Decimal | None = None
    per_hour: Decimal | None = None
    annual_days: Decimal | None = None


def _rule_days(rule: ProvincialLeaveRule | None) -> Decimal | None:
    if rule is None:
        return None
    if rule.leave_type == LeaveType.VACATION:
        return (rule.weeks or ZERO) * WORK_DAYS_IN_A_WEEK
    return rule.days


def _at_least(own: Decimal | None, minimum: Decimal | None) -> Decimal | None:
    if own is None:
        return minimum
    if minimum is None:
        return own
    return max(own, minimum)


def entitlement(policy: LeavePolicy, worker: Any, day: dt.date) -> Entitlement:
    years = years_of_service(worker, day, keep_service=policy.keep_service_on_rehire)
    rule = (
        rule_for(policy.jurisdiction, policy.leave_type, years, day)
        if policy.jurisdiction
        else None
    )
    pct = rule.vacation_pct if rule is not None else None
    method = policy.accrual_method
    if method == AccrualMethod.PER_PERIOD_PCT:
        value = pct if policy.follows_rule else _at_least(policy.accrual_rate, pct)
        return Entitlement(years, rule, pct=value)
    if method == AccrualMethod.PER_HOUR:
        minimum = pct / HUNDRED if pct is not None else None
        value = minimum if policy.follows_rule else _at_least(policy.accrual_rate, minimum)
        return Entitlement(years, rule, per_hour=value)
    if method == AccrualMethod.ANNUAL_GRANT:
        days = _rule_days(rule)
        value = days if policy.follows_rule else _at_least(policy.annual_days, days)
        return Entitlement(years, rule, annual_days=value)
    return Entitlement(years, rule)


def next_step(policy: LeavePolicy, worker: Any, day: dt.date) -> tuple[dt.date, Any] | None:
    """The next change of the rule by years of service after ``day``: (anniversary, rule) — e.g.
    Ontario vacation 4 % → 6 % and 3 weeks on the 5th anniversary. None when no higher step."""
    if not policy.jurisdiction:
        return None
    years = years_of_service(worker, day, keep_service=policy.keep_service_on_rehire)
    start = service_start(worker, day, keep_service=policy.keep_service_on_rehire)
    if start is None:
        return None
    upcoming = (
        ProvincialLeaveRule.objects.on(day)
        .filter(
            jurisdiction=policy.jurisdiction,
            leave_type=policy.leave_type,
            service_years__gt=years,
        )
        .order_by("service_years")
        .first()
    )
    if upcoming is None:
        return None
    return anniversary(start, upcoming.service_years), upcoming


# ---- which policies apply ------------------------------------------------------------------------


def applies_to(policy: LeavePolicy, worker: Any, day: dt.date) -> bool:
    from numo9.people.models import WorkerType
    from numo9.people.provinces import province_on

    if not policy.active or policy.deleted_at is not None or worker.type != WorkerType.EMPLOYEE:
        return False
    if policy.jurisdiction in ("", FEDERAL):
        return True
    province = province_on(worker, day) or worker.province_of_employment
    return bool(province == policy.jurisdiction)


def policies_for(worker: Any, day: dt.date, leave_type: str | None = None) -> list[LeavePolicy]:
    rows = LeavePolicy.objects.filter(
        organisation_id=worker.organisation_id, active=True, deleted_at__isnull=True
    )
    if leave_type:
        rows = rows.filter(leave_type=leave_type)
    return [p for p in rows.order_by("leave_type", "name") if applies_to(p, worker, day)]


# ---- accruals ------------------------------------------------------------------------------------


def _require(policy: LeavePolicy, worker: Any, methods: tuple[str, ...]) -> None:
    from numo9.people.models import WorkerType

    if policy.accrual_method not in methods:
        raise LeaveError.on(
            "accrual_method",
            _("%(policy)s doesn't accrue this way.") % {"policy": policy.name},
            "leave.accrual.method",
        )
    if not policy.active:
        raise LeaveError.on(
            "policy",
            _("%(policy)s is inactive: nothing accrues.") % {"policy": policy.name},
            "leave.accrual.inactive",
        )
    if worker.type != WorkerType.EMPLOYEE:
        raise LeaveError.on(
            "worker",
            _("Contractors don't accrue leave."),
            "leave.accrual.contractor",
        )


def accrue_period(
    policy: LeavePolicy,
    worker: Any,
    *,
    period_start: dt.date,
    period_end: dt.date,
    hours_worked: Decimal,
    earnings: Decimal | None = None,
    source_key: str = "",
    user: Any = None,
) -> Posted | None:
    """The accrual of one pay period (module docstring); None when nothing accrues."""
    _require(policy, worker, (AccrualMethod.PER_PERIOD_PCT, AccrualMethod.PER_HOUR))
    if period_end < period_start:
        raise LeaveError.on(
            "period_end", _("A pay period can't end before it starts."), "leave.accrual.period"
        )
    hours_worked = Decimal(hours_worked)
    if hours_worked < 0 or (earnings is not None and Decimal(earnings) < 0):
        raise LeaveError.on(
            "hours_worked",
            _("Hours worked and earnings can't be negative."),
            "leave.accrual.negative",
        )
    granted = entitlement(policy, worker, period_end)
    amount: Decimal | None = None
    if policy.accrual_method == AccrualMethod.PER_PERIOD_PCT:
        rate = granted.pct
        hours = hours_worked * rate / HUNDRED if rate is not None else None
        if rate is not None and earnings is not None:
            amount = Decimal(earnings) * rate / HUNDRED
    else:
        rate = granted.per_hour
        hours = hours_worked * rate if rate is not None else None
    if rate is None or hours is None:
        raise LeaveError.on(
            "accrual_rate",
            _("%(policy)s has no accrual rate for this leave: enter one on the policy.")
            % {"policy": policy.name},
            "leave.accrual.no_rate",
        )
    hours = hours.quantize(HOUR_PLACES, ROUND_HALF_UP)
    if hours == 0 and not amount:
        return None
    detail = {
        "method": policy.accrual_method,
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "hours_worked": str(hours_worked),
        "earnings": None if earnings is None else str(earnings),
        "years_of_service": granted.years,
        "rule": str(granted.rule) if granted.rule else None,
    }
    return post(
        worker,
        policy,
        EntryKind.ACCRUAL,
        effective_date=period_end,
        hours=hours,
        amount=amount,
        rate=rate,
        source_key=source_key or f"accrual:{period_start.isoformat()}:{period_end.isoformat()}",
        detail=detail,
        user=user,
    )


def grant_day(worker: Any, year: int) -> dt.date | None:
    """1 January, or the hire day for someone hired during the year; None when the worker isn't
    employed at any time that year."""
    first, last = dt.date(year, 1, 1), dt.date(year, 12, 31)
    hired: dt.date = worker.hire_date
    if hired > last:
        return None
    if worker.termination_date is not None and worker.termination_date < first:
        return None
    return max(first, hired)


def grant_year(policy: LeavePolicy, worker: Any, year: int, *, user: Any = None) -> Posted | None:
    """The yearly grant (module docstring); None when the worker isn't employed that year or the
    entitlement is zero."""
    _require(policy, worker, (AccrualMethod.ANNUAL_GRANT,))
    day = grant_day(worker, year)
    if day is None:
        return None
    granted = entitlement(policy, worker, day)
    if not granted.annual_days:
        return None
    return post(
        worker,
        policy,
        EntryKind.ACCRUAL,
        effective_date=day,
        days=granted.annual_days,
        source_key=f"grant:{year}",
        detail={
            "method": policy.accrual_method,
            "year": year,
            "years_of_service": granted.years,
            "rule": str(granted.rule) if granted.rule else None,
        },
        user=user,
    )


__all__ = [
    "Entitlement",
    "accrue_period",
    "anniversary",
    "applies_to",
    "completed_years",
    "entitlement",
    "grant_day",
    "grant_year",
    "next_step",
    "policies_for",
    "service_start",
    "years_of_service",
]
