"""Statutory holidays in a pay run (N-13-T09): the run panel's data and the generated stub lines.

``run_holidays(run)`` — the holidays whose **day off** (the observed day of a weekend holiday)
falls in the run's period, for each province of employment in the run (the organisation's own
calendar changes applied); a year without a calendar is reported (``missing``), never read as "no
holidays".

For each line and holiday, ``line_holidays(run, line)`` runs the N-13-T04 → T06 chain
(``numo9.holidays.premium.holiday_pay_for``) with inputs built from the run:

- **rule** — the ``StatPayRule`` of the line's province in force on the holiday (none: the row
  says so — no stat pay is invented);
- **attendance** — a Monday–Friday schedule without the statutory days off (the employee's
  employment dates), every scheduled day up to ``as_of`` (default today) worked except approved
  leave (paid leave → paid days off, unpaid leave → excused) and the days the payroll officer
  marked absent without reason on the panel (``HolidayAttendance.absent_days``); hours worked on
  the holiday make it a scheduled, worked day. A first scheduled day after the holiday later than
  ``as_of`` leaves eligibility pending (held, not paid);
- **earnings** — the earning items of the worker's posted runs (posted / paid, not reversal runs)
  whose period overlaps the rule's lookback window, plus the current line's items (without the
  generated statutory holiday, premium and vacation pay lines being replaced), each spread
  evenly over its run's calendar days (``Earning.spread``) and mapped to ``EarningKind`` by code
  (salary / hourly → regular, overtime / double time → overtime, commission, vacation pay,
  statutory holiday pay, holiday premium, other);
- **regular rate** — the hourly rate, or for a salary the annual salary ÷ (hours per period × pay
  periods a year, else 1,950 h = 37.5 h × 52).

**What is paid** — ``apply_stat_holiday_pay(run, line)`` (calculator and population hook, regular
runs, registered after N-03's pay items and before vacation pay) replaces the generated lines:

- "Statutory holiday pay" (system type ``stat_holiday_pay``) — the holiday pay of every holiday
  the employee is **eligible** for and takes off (not with a substitute day: then it is owed on
  that day). A **salaried** employee's salary already pays the day off, so their holiday pay is
  shown "in salary" and not added again;
- "Holiday premium" (code ``holiday_premium``, wages) — hours worked on a holiday at the rule's
  multiplier (straight time with a substitute day; the not-eligible multiplier otherwise).

``stat_holiday_panel(run)`` is the run panel (wireframe N-13.2): the holidays with their
provinces, each employee's eligibility with the reasons, the formula with its arithmetic, holiday
pay, hours worked, premium, the rule's confirmation (amber "Check" while unconfirmed), missing
calendars, provinces without a rule, and the totals.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from .eligibility import Attendance, EligibilityStatus, scheduled_work_days
from .models import EarningKind, HolidayAttendance, HolidayError, StatPayRule, stat_pay_rule_for
from .premium import HolidayPay, holiday_pay_for
from .services import Holiday, HolidayCalendarMissing, holidays_between
from .statpay import Earning, lookback_window, money

ZERO = Decimal("0")
DAY = dt.timedelta(days=1)
STAT_PAY_CODE = "stat_holiday_pay"
PREMIUM_CODE = "holiday_premium"
GENERATED_CODES: frozenset[str] = frozenset({STAT_PAY_CODE, PREMIUM_CODE, "vacation_pay"})
#: Hours in a year for a salaried rate when the pay setup has no hours (37.5 h × 52 weeks).
DEFAULT_YEARLY_HOURS = Decimal("1950")
#: How far after the holiday attendance is read (the first scheduled day after).
AFTER_DAYS = 14

#: pay item code → the stat-pay rule's kind of earnings.
EARNING_KINDS: dict[str, str] = {
    "salary": EarningKind.REGULAR,
    "hourly": EarningKind.REGULAR,
    "retro_pay": EarningKind.REGULAR,
    "overtime": EarningKind.OVERTIME,
    "double_time": EarningKind.OVERTIME,
    "commission": EarningKind.COMMISSION,
    "vacation_pay": EarningKind.VACATION_PAY,
    STAT_PAY_CODE: EarningKind.STAT_HOLIDAY_PAY,
    PREMIUM_CODE: EarningKind.HOLIDAY_PREMIUM,
    "sick_pay": EarningKind.PAID_SICK,
}


def today() -> dt.date:
    """The last day attendance is known by default (tests replace it)."""
    return timezone.localdate()


def earning_kind(code: str) -> str:
    return EARNING_KINDS.get(code, EarningKind.OTHER)


# ---- the holidays of a run -------------------------------------------------------------------


@dataclass
class RunHolidays:
    """``by_province`` — province → holidays whose day off is in the period; ``missing`` —
    (province, year) without a calendar."""

    by_province: dict[str, list[Holiday]] = field(default_factory=dict)
    missing: list[tuple[str, int]] = field(default_factory=list)


def holidays_for(run: Any, province: str) -> list[Holiday]:
    """The holidays of ``province`` whose day off is in the run's period (raises
    ``HolidayCalendarMissing``)."""
    found = holidays_between(run.period_start, run.period_end, province, run.organisation)
    return [h for h in found if run.period_start <= h.observed_on <= run.period_end]


def run_holidays(run: Any) -> RunHolidays:
    result = RunHolidays()
    provinces = sorted({p for p in run.lines.values_list("province", flat=True) if p})
    for province in provinces:
        try:
            result.by_province[province] = holidays_for(run, province)
        except HolidayCalendarMissing as missing:
            result.missing.append((province, missing.year))
    return result


# ---- inputs for one line ---------------------------------------------------------------------


def _dates(start: dt.date, end: dt.date) -> list[dt.date]:
    return [start + i * DAY for i in range((end - start).days + 1)]


def leave_days(worker: Any, start: dt.date, end: dt.date) -> tuple[set[dt.date], set[dt.date]]:
    """(paid days off, unpaid days off) of the worker's approved leave between the dates."""
    from numo9.leave.models import LeaveRequest, LeaveType, RequestStatus

    paid: set[dt.date] = set()
    unpaid: set[dt.date] = set()
    rows = LeaveRequest.objects.filter(
        worker=worker, status=RequestStatus.APPROVED, start_date__lte=end, end_date__gte=start
    ).select_related("policy")
    for row in rows:
        days = _dates(max(row.start_date, start), min(row.end_date, end))
        (unpaid if row.policy.leave_type == LeaveType.UNPAID else paid).update(days)
    return paid, unpaid


def attendance_for(
    run: Any,
    line: Any,
    holiday: dt.date,
    rule: StatPayRule,
    record: HolidayAttendance | None,
    as_of: dt.date,
) -> Attendance:
    """The attendance input (module docstring)."""
    worker = line.worker
    window = lookback_window(rule, holiday)
    start = min(
        window.start,
        holiday - (rule.qualifying_window_days or 0) * DAY,
        holiday - 7 * (rule.regular_day_window_weeks or 0) * DAY,
    )
    end = holiday + AFTER_DAYS * DAY
    scheduled = set(scheduled_work_days(start, end, line.province, run.organisation))
    first = worker.hire_date
    last = worker.termination_date
    scheduled = {d for d in scheduled if d >= first and (last is None or d <= last)}
    absent = set(record.absences) if record is not None else set()
    worked_holiday = record is not None and Decimal(record.hours_worked) > 0
    if worked_holiday:
        scheduled.add(holiday)
    elif holiday in absent:
        scheduled.add(holiday)  # scheduled on the holiday and didn't show up
    paid, unpaid = leave_days(worker, start, end)
    worked = {d for d in scheduled if d <= as_of and d not in absent and d not in paid | unpaid}
    if worked_holiday:
        worked.add(holiday)
    return Attendance(
        hire_date=first,
        termination_date=last,
        scheduled_days=frozenset(scheduled),
        worked_days=frozenset(worked),
        paid_days_off=frozenset(d for d in paid if d in scheduled),
        excused_days=frozenset(d for d in unpaid if d in scheduled),
        as_of=as_of,
    )


def _spread_items(
    items: Iterable[tuple[str, Decimal]], start: dt.date, end: dt.date, reference: str
) -> list[Earning]:
    earnings: list[Earning] = []
    for code, amount in items:
        if amount:
            earnings += Earning.spread(start, end, earning_kind(code), amount, reference=reference)
    return earnings


def earnings_for(run: Any, line: Any, window_start: dt.date, window_end: dt.date) -> list[Earning]:
    """The earnings input (module docstring)."""
    from numo9.payroll.models import POSTED_STATUSES, PayItemKind, PayRunItem, PayRunType

    earnings: list[Earning] = []
    rows = (
        PayRunItem.objects.filter(
            line__worker_id=line.worker_id,
            kind=PayItemKind.EARNING,
            line__run__status__in=sorted(POSTED_STATUSES),
            line__run__deleted_at__isnull=True,
            line__run__period_start__lte=window_end,
            line__run__period_end__gte=window_start,
        )
        .exclude(line__run__run_type=PayRunType.REVERSAL)
        .exclude(line__run_id=run.pk)
        .values_list(
            "line__run_id", "line__run__period_start", "line__run__period_end", "code", "amount"
        )
        .order_by("line__run_id", "id")
    )
    by_run: dict[int, tuple[dt.date, dt.date, list[tuple[str, Decimal]]]] = {}
    for run_id, start, end, code, amount in rows:
        by_run.setdefault(run_id, (start, end, []))[2].append((code, Decimal(amount)))
    for run_id, (start, end, items) in by_run.items():
        earnings += _spread_items(items, start, end, f"payrun:{run_id}")
    current = [
        (item.code, Decimal(item.amount))
        for item in line.items.filter(kind=PayItemKind.EARNING)
        if not (item.code in GENERATED_CODES and not item.manual and item.source_id is None)
    ]
    earnings += _spread_items(current, run.period_start, run.period_end, f"payrun:{run.pk}")
    return earnings


def regular_rate(run: Any, line: Any) -> Decimal:
    """The hourly rate, or a salary's annual amount ÷ its yearly hours (module docstring)."""
    from numo9.payroll.models import PayBasis
    from numo9.payroll.population import pay_on

    if line.rate is None:
        return ZERO
    if line.pay_basis == PayBasis.HOURLY:
        return Decimal(line.rate)
    pay = pay_on(line.worker, run.schedule, run.period_end)
    yearly = DEFAULT_YEARLY_HOURS
    if pay is not None and pay.hours_per_period and run.schedule is not None:
        yearly = Decimal(pay.hours_per_period) * Decimal(run.schedule.periods_per_year)
    return money(Decimal(line.rate) / yearly) if yearly else ZERO


# ---- one line ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class HolidayRow:
    """One employee and one holiday of the panel. ``pay`` — the chain's result (None without a
    rule); ``holiday_pay`` — what the "Statutory holiday pay" line pays for it; ``premium`` — the
    "Holiday premium"; ``in_salary`` — the holiday pay is paid by the salary."""

    line: Any
    holiday: Holiday
    rule: StatPayRule | None
    pay: HolidayPay | None
    record: HolidayAttendance | None
    holiday_pay: Decimal = ZERO
    premium: Decimal = ZERO
    in_salary: bool = False

    @property
    def status(self) -> str:
        return self.pay.eligibility.status if self.pay is not None else "no_rule"


def _records(run: Any, line: Any) -> dict[dt.date, HolidayAttendance]:
    rows = HolidayAttendance.objects.filter(run_id=run.pk, worker_id=line.worker_id)
    return {row.holiday: row for row in rows}


def line_holidays(
    run: Any, line: Any, as_of: dt.date | None = None, holidays: list[Holiday] | None = None
) -> list[HolidayRow]:
    """The panel rows of one line (module docstring); [] when its province has no holiday in
    the period or no calendar."""
    from numo9.payroll.models import PayBasis

    if not line.province:
        return []
    if holidays is None:
        try:
            holidays = holidays_for(run, line.province)
        except HolidayCalendarMissing:
            return []
    if not holidays:
        return []
    day = as_of or today()
    records = _records(run, line)
    rate = regular_rate(run, line)
    salaried = line.pay_basis == PayBasis.SALARY
    rows: list[HolidayRow] = []
    for holiday in holidays:
        off = holiday.observed_on
        record = records.get(off)
        employed = line.worker.hire_date <= off and (
            line.worker.termination_date is None or line.worker.termination_date >= off
        )
        rule = stat_pay_rule_for(line.province, off, hire_date=line.worker.hire_date)
        if rule is None or not employed:
            if rule is None:
                rows.append(HolidayRow(line, holiday, None, None, record))
            continue
        window = lookback_window(rule, off)
        hours = Decimal(record.hours_worked) if record is not None else ZERO
        substitute = bool(record.substitute_day) if record is not None else False
        inputs = (
            rule,
            off,
            attendance_for(run, line, off, rule, record, day),
            earnings_for(run, line, window.start, window.end),
        )
        wants_substitute = substitute and rule.substitute_day_allowed and hours > 0
        try:
            pay = holiday_pay_for(
                *inputs, hours_worked=hours, regular_rate=rate, substitute_day=wants_substitute
            )
        except HolidayError:  # a substitute day for someone not (yet) entitled: premium instead
            pay = holiday_pay_for(*inputs, hours_worked=hours, regular_rate=rate)
        paid_now = pay.premium.holiday_pay if pay.eligibility.eligible else ZERO
        rows.append(
            HolidayRow(
                line,
                holiday,
                rule,
                pay,
                record,
                holiday_pay=ZERO if salaried else paid_now,
                premium=pay.premium.premium,
                in_salary=salaried and pay.eligibility.eligible,
            )
        )
    return rows


# ---- the calculator ------------------------------------------------------------------------------


def _generated(line: Any) -> Any:
    from numo9.payroll.models import PayItemKind

    return line.items.filter(
        kind=PayItemKind.EARNING,
        code__in=(STAT_PAY_CODE, PREMIUM_CODE),
        manual=False,
        source__isnull=True,
    )


def apply_stat_holiday_pay(run: Any, line: Any) -> None:
    """The calculator / population hook (module docstring)."""
    from numo9.payroll.item_seed import display_name
    from numo9.payroll.models import PayItemKind, PayItemType, PayRunItem, PayRunType

    _generated(line).delete()
    if run.run_type != PayRunType.REGULAR:
        return
    rows = line_holidays(run, line)
    paid = [row for row in rows if row.holiday_pay > 0]
    worked = [row for row in rows if row.premium > 0]
    if paid:
        kind = PayItemType.objects.filter(
            organisation_id=line.organisation_id, code=STAT_PAY_CODE, deleted_at__isnull=True
        ).first()
        names = ", ".join(row.holiday.label(get_language() or "en") for row in paid)
        label = display_name(kind) if kind is not None else _("Statutory holiday pay")
        PayRunItem(
            organisation_id=line.organisation_id,
            line=line,
            kind=PayItemKind.EARNING,
            code=STAT_PAY_CODE,
            item_type=kind,
            description=f"{label} · {names}"[:200],
            quantity=Decimal(len(paid)),
            amount=money(sum((row.holiday_pay for row in paid), ZERO)),
            account=kind.gl_account if kind is not None else None,
            manual=False,
            sort=30,
        ).save()
    if worked:
        hours = sum((row.pay.premium.hours for row in worked if row.pay is not None), ZERO)
        PayRunItem(
            organisation_id=line.organisation_id,
            line=line,
            kind=PayItemKind.EARNING,
            code=PREMIUM_CODE,
            description=_("Holiday premium"),
            quantity=hours,
            amount=money(sum((row.premium for row in worked), ZERO)),
            manual=False,
            sort=31,
        ).save()


# ---- the panel ----------------------------------------------------------------------------------


def _reasons(row: HolidayRow) -> list[dict[str, Any]]:
    if row.pay is None:
        return [
            {
                "code": "holidays.statpay.no_rule",
                "message": _(
                    "There is no statutory holiday pay rule for %(province)s yet: enter the pay "
                    "by hand if it is owed."
                )
                % {"province": row.line.province},
                "day": None,
            }
        ]
    return [
        {
            "code": reason.code,
            "message": reason.message,
            "day": reason.day.isoformat() if reason.day else None,
        }
        for reason in row.pay.eligibility.reasons
    ]


def row_body(row: HolidayRow) -> dict[str, Any]:
    pay = row.pay
    rule = row.rule
    return {
        "line": row.line.pk,
        "worker": {"id": str(row.line.worker.public_id), "name": str(row.line.worker)},
        "province": row.line.province,
        "holiday": row.holiday.observed_on.isoformat(),
        "holiday_name": row.holiday.label(get_language() or "en"),
        "status": row.status,
        "eligible": bool(pay is not None and pay.eligibility.eligible),
        "reasons": _reasons(row),
        "formula": pay.stat_pay.formula if pay is not None else "",
        "computed": f"{pay.stat_pay.amount:.2f}" if pay is not None else None,
        "holiday_pay": f"{row.holiday_pay:.2f}",
        "in_salary": row.in_salary,
        "hours_worked": f"{pay.premium.hours:.2f}" if pay is not None else "0.00",
        "premium": f"{row.premium:.2f}",
        "premium_formula": pay.premium.formula if pay is not None and pay.premium.hours else "",
        "substitute_day": bool(pay is not None and pay.premium.substitute_day),
        "substitute_allowed": bool(rule is not None and rule.substitute_day_allowed),
        "absent_days": list(row.record.absent_days) if row.record is not None else [],
        "rule": (
            {
                "jurisdiction": rule.jurisdiction,
                "variant": rule.variant,
                "source": rule.source,
                "client_confirmed": rule.client_confirmed,
            }
            if rule is not None
            else None
        ),
    }


def stat_holiday_panel(run: Any, as_of: dt.date | None = None) -> dict[str, Any]:
    """The run panel (module docstring)."""
    found = run_holidays(run)
    holidays: dict[dt.date, dict[str, Any]] = {}
    for province, items in found.by_province.items():
        for h in items:
            entry = holidays.setdefault(
                h.observed_on,
                {
                    "date": h.date.isoformat(),
                    "observed_on": h.observed_on.isoformat(),
                    "name": h.label(get_language() or "en"),
                    "code": h.code,
                    "provinces": [],
                },
            )
            entry["provinces"].append(province)
    rows: list[HolidayRow] = []
    lines = run.lines.select_related("worker").order_by(
        "worker__legal_last_name", "worker__legal_first_name", "id"
    )
    for line in lines:
        in_period = found.by_province.get(line.province)
        if in_period:
            rows += line_holidays(run, line, as_of, in_period)
    salaried = [r for r in rows if r.in_salary]
    unconfirmed = sorted(
        {r.rule.jurisdiction for r in rows if r.rule is not None and not r.rule.client_confirmed}
    )
    return {
        "period_start": run.period_start.isoformat(),
        "period_end": run.period_end.isoformat(),
        "holidays": [holidays[k] for k in sorted(holidays)],
        "missing_calendars": [{"jurisdiction": p, "year": y} for p, y in found.missing],
        "no_rule": sorted({r.line.province for r in rows if r.rule is None}),
        "unconfirmed": unconfirmed,
        "rows": [row_body(r) for r in rows],
        "eligible": sum(1 for r in rows if r.status == EligibilityStatus.ELIGIBLE),
        "totals": {
            "holiday_pay": f"{sum((r.holiday_pay for r in rows), ZERO):.2f}",
            "in_salary": f"{sum((r.pay.stat_pay.amount for r in salaried if r.pay), ZERO):.2f}",
            "premium": f"{sum((r.premium for r in rows), ZERO):.2f}",
        },
    }


__all__ = [
    "EARNING_KINDS",
    "HolidayRow",
    "apply_stat_holiday_pay",
    "attendance_for",
    "earnings_for",
    "line_holidays",
    "run_holidays",
    "stat_holiday_panel",
]
