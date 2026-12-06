"""Run population (N-02-T07): who a regular run pays, and their regular pay for the period.

``create_regular_run(schedule, period_start, period_end, pay_date=None, user=…)`` creates a
draft regular run (pay date = the period's pay date after the holiday rule, N-02-T03, unless
given) and populates it;
``populate(run)`` (re)fills a draft or calculated run — calling it again adds newly eligible
workers and refreshes their generated regular-pay item; items typed by a person are kept.

**Who** — employees (never contractors: N-11 routes them to T4A without source deductions) whose
``WorkerPay`` on the run's schedule is in force during the period and who are employed on at
least one day of it (``EmploymentPeriod``: hire → termination, a rehire's new period counts). A
worker terminated before the period starts is never added; one terminated during it is paid to
the termination day. Draft workers (not yet activated) are left out.

**How much** — the ``WorkerPay`` row in force on the last day employed in the period:

- salary: annual salary ÷ periods a year (T4127 P), × days employed ÷ days in the period for a
  joiner or leaver (**calendar days**, both ends included): 61,000.00 ÷ 26 = 2,346.15 for a full
  period; hired on day 6 of 14 → × 9 / 14 = 1,508.24;
- hourly: hours per period × the same fraction (hours rounded to 0.01) × hourly rate — approved
  timesheet hours (J-02) replace them in N-02-T16.

Amounts are rounded once, to the cent, half up. Each line snapshots the province of employment
on the pay date and the department (tracking ``department``, M-02-T07) on the last day employed.

After a worker's line is filled, the ``POPULATION_HOOKS`` run (N-03: the worker's pay items
become run items, ``numo9.payroll.items``).

``add_worker(run, worker)`` adds one worker by hand with the same rules: no run takes a worker
who is a contractor on the run's pay date (``payroll.run.contractor`` — N-11-T06 reads
``people.classification.payroll_treatment``, never ``Worker.type``); a regular run refuses a
worker not employed during the period (``payroll.run.not_employed``). Off-cycle runs (N-02-T12)
take workers by hand: a termination run may pay someone after their termination date.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import models, transaction
from django.utils.translation import gettext as _

from numo9.people.models import EmploymentPeriod, Worker, WorkerStatus
from numo9.tenancy.context import org_context

from .models import (
    PayBasis,
    PayItemKind,
    PayRun,
    PayRunItem,
    PayRunLine,
    PayRunType,
    PaySchedule,
    WorkerPay,
)
from .runs import PayRunRefused, assert_editable, locked, mark_edited, person

CENT = Decimal("0.01")
#: ``hook(run, line)`` — runs after a worker's line is filled (N-03 adds the worker's pay items).
PopulationHook = Callable[[PayRun, PayRunLine], None]
POPULATION_HOOKS: list[PopulationHook] = []

#: The generated regular-pay item codes (replaced on every population).
REGULAR_CODES: dict[str, str] = {PayBasis.SALARY: "salary", PayBasis.HOURLY: "hourly"}


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Proration:
    days_in_period: int
    days_paid: int
    last_day: dt.date  # the last day employed in the period

    @property
    def full(self) -> bool:
        return self.days_paid == self.days_in_period


def _overlap(a: dt.date, b: dt.date, c: dt.date, d: dt.date | None) -> tuple[dt.date, dt.date]:
    return max(a, c), min(b, d) if d is not None else b


def proration(worker: Worker, start: dt.date, end: dt.date) -> Proration | None:
    """Calendar days the worker is employed between ``start`` and ``end`` (both included)."""
    days_paid = 0
    last: dt.date | None = None
    periods = EmploymentPeriod.objects.filter(worker=worker, start_date__lte=end).filter(
        models.Q(end_date__isnull=True) | models.Q(end_date__gte=start)
    )
    for period in periods:
        first, final = _overlap(start, end, period.start_date, period.end_date)
        if final >= first:
            days_paid += (final - first).days + 1
            last = final if last is None or final > last else last
    if not days_paid or last is None:
        return None
    return Proration((end - start).days + 1, days_paid, last)


def pay_on(worker: Worker, schedule: PaySchedule | None, day: dt.date) -> WorkerPay | None:
    rows = WorkerPay.objects.filter(
        worker=worker, deleted_at__isnull=True, effective_from__lte=day
    ).filter(models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=day))
    if schedule is not None:
        rows = rows.filter(schedule=schedule)
    found: WorkerPay | None = rows.order_by("-effective_from").first()
    return found


def regular_amount(pay: WorkerPay, schedule: PaySchedule, share: Proration) -> dict[str, Any]:
    """The generated regular-pay item for a worker (module docstring)."""
    fraction = Decimal(share.days_paid) / Decimal(share.days_in_period)
    if pay.pay_basis == PayBasis.SALARY:
        per_period = Decimal(pay.annual_salary or 0) / Decimal(schedule.periods_per_year)
        amount = money(per_period if share.full else per_period * fraction)
        return {
            "code": REGULAR_CODES[PayBasis.SALARY],
            "quantity": Decimal(share.days_paid),
            "rate": money(per_period),
            "amount": amount,
            "description": _("Salary"),
        }
    hours = Decimal(pay.hours_per_period or 0)
    if not share.full:
        hours = money(hours * fraction)
    rate = Decimal(pay.hourly_rate or 0)
    return {
        "code": REGULAR_CODES[PayBasis.HOURLY],
        "quantity": hours,
        "rate": rate,
        "amount": money(hours * rate),
        "description": _("Regular hours"),
    }


def eligible_workers(run: PayRun) -> list[Worker]:
    """Employees with pay on the run's schedule during its period, employed on one of its days."""
    if run.schedule_id is None:
        return []
    ids = (
        WorkerPay.objects.filter(
            schedule_id=run.schedule_id,
            deleted_at__isnull=True,
            effective_from__lte=run.period_end,
        )
        .filter(models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=run.period_start))
        .values("worker_id")
    )
    workers = (
        Worker.objects.filter(pk__in=ids, deleted_at__isnull=True)
        .exclude(status=WorkerStatus.DRAFT)
        .order_by("legal_last_name", "legal_first_name", "id")
    )
    # N-11-T06: the treatment on the pay date decides (a reclassification effective before the
    # pay date counts even if Worker.type hasn't followed yet), never Worker.type itself.
    return [
        w
        for w in workers
        if regular_run_allowed(w, run.pay_date)
        and proration(w, run.period_start, run.period_end) is not None
    ]


def regular_run_allowed(worker: Worker, pay_date: dt.date) -> bool:
    """N-11 ``payroll_treatment(worker, pay_date).regular_run_allowed`` — false for a worker
    determined a contractor on the pay date (paid without source deductions, T4A box 048)."""
    from numo9.people.classification import payroll_treatment

    return bool(payroll_treatment(worker, pay_date).regular_run_allowed)


def contractor_refusal(worker: Worker, run: PayRun) -> PayRunRefused:
    return PayRunRefused(
        _(
            "%(worker)s is a contractor on %(date)s: contractors are paid without CPP, EI or "
            "income tax withheld, outside pay runs — their fees go on a T4A (box 048). Pay them "
            "through a bill instead."
        ),
        code="payroll.run.contractor",
        params={"worker": str(worker), "date": run.pay_date.isoformat()},
    )


def _snapshot(line: PayRunLine, worker: Worker, run: PayRun, last_day: dt.date) -> None:
    from numo9.people.provinces import province_on
    from numo9.people.tracking import department_of, department_tracking

    line.province = province_on(worker, run.pay_date) or worker.province_of_employment
    line.department = department_of(worker, last_day)
    line.tracking = department_tracking(worker, last_day)


def _fill(run: PayRun, worker: Worker) -> PayRunLine:
    """Create or refresh the worker's line and generated regular-pay item."""
    share = proration(worker, run.period_start, run.period_end)
    line = PayRunLine.objects.filter(run=run, worker=worker).first()
    if line is None:
        line = PayRunLine(organisation_id=run.organisation_id, run=run, worker=worker)
    if share is None:
        share = Proration((run.period_end - run.period_start).days + 1, 0, run.period_end)
    pay = pay_on(worker, run.schedule, share.last_day)
    _snapshot(line, worker, run, share.last_day)
    line.days_in_period, line.days_paid = share.days_in_period, share.days_paid
    line.pay_basis = pay.pay_basis if pay is not None else PayBasis.NONE
    line.rate = (
        (pay.annual_salary if pay.pay_basis == PayBasis.SALARY else pay.hourly_rate)
        if pay is not None
        else None
    )
    line.save()
    line.items.filter(
        kind=PayItemKind.EARNING, code__in=REGULAR_CODES.values(), manual=False
    ).delete()
    schedule = run.schedule if run.run_type == PayRunType.REGULAR else None
    # Regular pay a person typed over (hours changed on the grid, N-02-T13) is kept, not doubled.
    typed = line.items.filter(
        kind=PayItemKind.EARNING, code__in=REGULAR_CODES.values(), manual=True
    ).exists()
    if pay is not None and schedule is not None and share.days_paid and not typed:
        values = regular_amount(pay, schedule, share)
        if pay.pay_basis == PayBasis.HOURLY:
            line.hours = values["quantity"]
        PayRunItem(
            organisation_id=run.organisation_id,
            line=line,
            kind=PayItemKind.EARNING,
            sort=0,
            manual=False,
            **values,
        ).save()
    for hook in list(POPULATION_HOOKS):
        hook(run, line)
    line.recompute()
    line.save()
    return line


def populate(run: PayRun) -> PayRun:
    """(Re)fill a regular draft or calculated run (module docstring)."""
    with org_context(run.organisation), transaction.atomic():
        current = locked(run)
        assert_editable(current)
        if current.run_type != PayRunType.REGULAR:
            return current
        for worker in eligible_workers(current):
            _fill(current, worker)
        mark_edited(current)
        current.recompute_totals()
        current.save()
        return current


def create_regular_run(
    schedule: PaySchedule,
    period_start: dt.date,
    period_end: dt.date,
    pay_date: dt.date | None = None,
    *,
    user: Any = None,
) -> PayRun:
    """A new draft regular run for the period, populated (pay date: the period's, after the
    schedule's holiday rule — N-02-T03 — unless given)."""
    from .periods import pay_date_for

    with org_context(schedule.organisation), transaction.atomic():
        run = PayRun(
            organisation_id=schedule.organisation_id,
            schedule=schedule,
            run_type=PayRunType.REGULAR,
            period_start=period_start,
            period_end=period_end,
            pay_date=pay_date or pay_date_for(schedule, period_end),
            created_by=person(user),
        )
        run.full_clean()
        run.save()
        return populate(run)


def add_worker(run: PayRun, worker: Worker) -> PayRunLine:
    """Add one worker by hand (module docstring)."""
    with org_context(run.organisation), transaction.atomic():
        current = locked(run)
        mark_edited(current)
        if not regular_run_allowed(worker, current.pay_date):
            raise contractor_refusal(worker, current)
        if (
            current.run_type == PayRunType.REGULAR
            and proration(worker, current.period_start, current.period_end) is None
        ):
            raise PayRunRefused(
                _(
                    "%(worker)s isn't employed between %(start)s and %(end)s, so they can't "
                    "be paid in this regular run. Use a termination run for final pay."
                ),
                code="payroll.run.not_employed",
                params={
                    "worker": str(worker),
                    "start": current.period_start.isoformat(),
                    "end": current.period_end.isoformat(),
                },
            )
        if PayRunLine.objects.filter(run=current, worker=worker).exists():
            raise PayRunRefused(
                _("%(worker)s is already in %(run)s."),
                code="payroll.run.duplicate_worker",
                params={"worker": str(worker), "run": str(current)},
            )
        line = _fill(current, worker)
        current.recompute_totals()
        current.save()
        return line
