"""Auto-fill of an ROE from payroll history (N-09-T03; docs/payroll/roe.md "Pay-period types and
the lookback").

``history(worker, first_day=…)`` → ``PayrollHistory``; ``payroll_history(worker, values)`` is the
``prefill.PREFILL_PROVIDERS`` provider (registered in ``RoeConfig.ready``) that turns it into ROE
blocks:

- **the pay runs read** — the worker's lines in the organisation's runs that are posted or paid,
  or calculated / submitted / approved (a final pay being approved), never drafts (no calculated
  bases), voided runs or their reversal runs, archived runs; only runs whose period ends on or after
  the first day worked (block 10 — a rehired worker's earlier employment stays out);
- **block 6** — the frequency of the worker's pay schedule in force on the last day paid (else the
  schedule of the latest regular run): weekly W, bi-weekly B, semi-monthly S, monthly M;
- **block 11, last day for which paid** — the last day employed (the pay run's proration: the
  employment period's end, never after the termination date) in the latest regular run with
  insurable earnings;
- **block 12, final pay period ending date** — the end of the schedule's pay period that contains
  block 11;
- **the pay periods** — the schedule's periods from block 12 back (pay period 1 = the final pay
  period) to the period containing the first day worked, at most the larger of the type's 15A /
  15C counts (``ROEPayPeriodRule``, data). Each line belongs to the pay period containing its
  regular run's period end; an off-cycle run (bonus, termination, correction) to the period
  containing its pay date — earnings are reported in the pay period they are paid in; a run paid
  after the final pay period counts in pay period 1 (confirm with Service Canada ROE Web guide);
- **15C** — each period's insurable earnings: Σ ``PayRunLine.bases["insurable"]`` (the EI-insurable
  base N-03 / N-04 store at calculation — non-cash benefits never count; worked out from the items
  when a line has no stored bases), every period of the 15C count reported, a period without
  earnings as 0.00; a negative period (a correction) is reported as 0.00;
- **15B** — Σ of the first 15B-count periods (bi-weekly 14, weekly 27…);
- **15A** — Σ insurable hours of the first 15A-count periods: per line the hours of its hourly
  items (regular hours, overtime, double time, hours worked on a holiday), else the line's hours,
  else for a salaried regular line its normal hours (WorkerPay hours per period, else 37.5 h a
  week — 1,950 h a year — ÷ the pay periods a year, prorated by the days paid). Off-cycle lines add
  only the hours their items carry.

Monies paid because of the separation (vacation pay on termination, statutory holiday pay for
holidays after the last day paid, severance…) belong in blocks 17A / 17B / 17C, not 15B / 15C:
``SEPARATION_PROVIDERS`` — ``provider(line, last_day_paid) -> Decimal`` the insurable part of a line
to leave out of its period (N-09-T04 registers the final-pay one).

A worker paid on more than one pay schedule in the lookback: their runs are placed in the pay
periods of the schedule in force on the last day paid (ROE Web takes one pay-period type per ROE;
a change of payroll frequency is itself reason K12) — ``schedules`` lists the schedules seen.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import models

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
#: Normal yearly hours of a salaried employee without hours on their pay (37.5 h × 52), the same
#: default as the statutory holiday pay's regular rate (numo9.holidays.payrun).
DEFAULT_YEARLY_HOURS = Decimal("1950")
#: Earning codes whose quantity is hours.
HOUR_CODES: frozenset[str] = frozenset({"hourly", "overtime", "double_time", "holiday_premium"})
FREQUENCY_TO_TYPE = {"weekly": "W", "biweekly": "B", "semi_monthly": "S", "monthly": "M"}

#: ``provider(line, last_day_paid) -> Decimal`` — insurable amounts of the line that are reported
#: in block 17 instead of 15B / 15C (module docstring; N-09-T04).
SEPARATION_PROVIDERS: list[Callable[[Any, dt.date], Decimal]] = []


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Period:
    """One pay period of the lookback (``number`` 1 = the final pay period)."""

    number: int
    start: dt.date
    end: dt.date
    earnings: Decimal = ZERO
    hours: Decimal = ZERO
    lines: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "period_number": self.number,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "earnings": f"{self.reported:.2f}",
            "hours": f"{money(self.hours):.2f}",
            "lines": self.lines,
        }

    @property
    def reported(self) -> Decimal:
        """15C amount: never negative."""
        return money(max(self.earnings, ZERO))


@dataclass
class PayrollHistory:
    """What the pay runs say about the worker's last pay periods (module docstring)."""

    pay_period_type: str
    first_day_worked: dt.date
    last_day_paid: dt.date
    final_pay_period_end: dt.date
    periods: list[Period]
    rule: Any
    schedules: list[str] = field(default_factory=list)
    lines: int = 0
    pending_lines: int = 0

    def _first(self, count: int) -> list[Period]:
        return [p for p in self.periods if p.number <= count]

    @property
    def pay_periods(self) -> list[dict[str, Any]]:
        """15C rows ``{"period_number", "amount"}`` (the type's 15C count)."""
        return [
            {"period_number": p.number, "amount": p.reported}
            for p in self._first(self.rule.earnings_periods)
        ]

    @property
    def insurable_earnings(self) -> Decimal:
        """15B."""
        return money(sum((p.reported for p in self._first(self.rule.total_earnings_periods)), ZERO))

    @property
    def insurable_hours(self) -> Decimal:
        """15A."""
        return money(sum((p.hours for p in self._first(self.rule.hours_periods)), ZERO))


# ---- the lines ---------------------------------------------------------------------------------


def lines_of(worker: Any, first_day: dt.date) -> models.QuerySet[Any]:
    """The worker's pay-run lines the ROE reads (module docstring)."""
    from numo9.payroll.models import POSTED_STATUSES, PayRunLine, PayRunStatus, PayRunType
    from numo9.payroll.statutory.ytd import PENDING_STATUSES

    return (
        PayRunLine.objects.filter(
            organisation_id=worker.organisation_id,
            worker=worker,
            run__deleted_at__isnull=True,
            run__status__in=set(POSTED_STATUSES) | set(PENDING_STATUSES),
            run__period_end__gte=first_day,
        )
        .exclude(run__status=PayRunStatus.VOIDED)
        .exclude(run__run_type=PayRunType.REVERSAL)
        .select_related("run", "run__schedule")
        .order_by("run__pay_date", "run_id")
    )


def insurable_earnings(line: Any) -> Decimal:
    """The line's EI-insurable earnings (stored base, else worked out from its items)."""
    stored = (line.bases or {}).get("insurable")
    if stored not in (None, ""):
        return Decimal(str(stored))
    from numo9.payroll.benefits import bases_for

    return Decimal(bases_for(line).insurable)


def insurable_hours(line: Any) -> Decimal:
    """The line's insurable hours (module docstring)."""
    from numo9.payroll.models import PayBasis, PayItemKind, PayRunType

    rows = line.items.filter(kind=PayItemKind.EARNING, code__in=HOUR_CODES).values_list(
        "quantity", flat=True
    )
    hours = sum((Decimal(q) for q in rows if q is not None), ZERO)
    if hours:
        return hours
    if line.hours:
        return Decimal(line.hours)
    run = line.run
    if (
        line.pay_basis != PayBasis.SALARY
        or run.run_type != PayRunType.REGULAR
        or run.schedule_id is None
        or not line.days_paid
    ):
        return ZERO
    from numo9.payroll.population import pay_on

    pay = pay_on(line.worker, run.schedule, run.period_end)
    per_period = (
        Decimal(pay.hours_per_period)
        if pay is not None and pay.hours_per_period
        else DEFAULT_YEARLY_HOURS / Decimal(run.schedule.periods_per_year)
    )
    if line.days_in_period and line.days_paid < line.days_in_period:
        per_period = per_period * Decimal(line.days_paid) / Decimal(line.days_in_period)
    return money(per_period)


def separation_amount(line: Any, last_day_paid: dt.date) -> Decimal:
    """Σ the ``SEPARATION_PROVIDERS`` for the line."""
    return sum((Decimal(p(line, last_day_paid)) for p in SEPARATION_PROVIDERS), ZERO)


# ---- schedule and dates ------------------------------------------------------------------------


def _no_days_off(day: dt.date) -> bool:
    return False


def _schedule(worker: Any, day: dt.date, lines: list[Any]) -> Any:
    from numo9.payroll.models import PayRunType
    from numo9.payroll.run_models import WorkerPay

    pay = (
        WorkerPay.objects.filter(worker=worker, deleted_at__isnull=True, effective_from__lte=day)
        .select_related("schedule")
        .order_by("-effective_from")
        .first()
    )
    if pay is not None:
        return pay.schedule
    regular = [ln for ln in lines if ln.run.run_type == PayRunType.REGULAR and ln.run.schedule_id]
    return regular[-1].run.schedule if regular else None


def _last_day_paid(worker: Any, lines: list[Any]) -> dt.date | None:
    from numo9.payroll.models import PayRunType
    from numo9.payroll.population import proration

    paid = [
        ln for ln in lines if ln.run.run_type == PayRunType.REGULAR and insurable_earnings(ln) > 0
    ]
    if not paid:
        return None
    latest = max(paid, key=lambda ln: (ln.run.period_end, ln.run_id))
    share = proration(worker, latest.run.period_start, latest.run.period_end)
    day = share.last_day if share is not None else latest.run.period_end
    if worker.termination_date is not None and worker.termination_date < day:
        day = worker.termination_date
    return day


def history(worker: Any, *, first_day: dt.date | None = None) -> PayrollHistory | None:
    """The worker's ROE pay-period history (module docstring); None without payroll data."""
    from numo9.payroll.models import PayRunType
    from numo9.payroll.periods import period_containing, periods_between
    from numo9.payroll.statutory.ytd import PENDING_STATUSES

    from .models import ROEPayPeriodRule

    first = first_day or worker.hire_date
    lines = list(lines_of(worker, first))
    if not lines:
        return None
    last_day = _last_day_paid(worker, lines)
    if last_day is None:
        return None
    schedule = _schedule(worker, last_day, lines)
    if schedule is None:
        return None
    code = FREQUENCY_TO_TYPE.get(str(schedule.frequency), "")
    rule = ROEPayPeriodRule.objects.filter(code=code).first()
    if rule is None:
        return None
    final = period_containing(schedule, last_day, days_off=_no_days_off)
    count = max(rule.hours_periods, rule.earnings_periods, rule.total_earnings_periods)
    windows = periods_between(schedule, min(first, final.start), final.end, days_off=_no_days_off)
    windows = [w for w in windows if w.end >= first][-count:]
    periods = [
        Period(number, w.start, w.end) for number, w in enumerate(reversed(windows), start=1)
    ]
    oldest = periods[-1].start
    for line in lines:
        run = line.run
        day = run.period_end if run.run_type == PayRunType.REGULAR else run.pay_date
        day = min(day, final.end)
        if day < oldest:
            continue
        period = next(p for p in periods if p.start <= day <= p.end)
        period.earnings += insurable_earnings(line) - separation_amount(line, last_day)
        period.hours += insurable_hours(line)
        period.lines += 1
    return PayrollHistory(
        pay_period_type=code,
        first_day_worked=first,
        last_day_paid=last_day,
        final_pay_period_end=final.end,
        periods=periods,
        rule=rule,
        schedules=sorted({str(ln.run.schedule) for ln in lines if ln.run.schedule_id}),
        lines=len(lines),
        pending_lines=sum(1 for ln in lines if ln.run.status in PENDING_STATUSES),
    )


def payroll_history(worker: Any, values: dict[str, Any]) -> dict[str, Any]:
    """``PREFILL_PROVIDERS`` provider: blocks 6, 11, 12, 15A, 15B and 15C from the pay runs."""
    found = history(worker, first_day=values.get("first_day_worked"))
    if found is None:
        return {}
    return {
        "pay_period_type": found.pay_period_type,
        "last_day_paid": found.last_day_paid,
        "final_pay_period_end": found.final_pay_period_end,
        "insurable_hours": found.insurable_hours,
        "insurable_earnings": found.insurable_earnings,
        "pay_periods": found.pay_periods,
    }
