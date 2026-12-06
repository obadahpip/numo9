"""Offboarding wizard (M-04-T09; wireframe M-04.3 ``m04-472-offboarding-wizard.svg``).

Five steps — last day and reason · final pay · access and equipment · ROE and documents · review —
and one action, ``complete(worker, plan, user)``, which in one transaction:

1. **terminates** the worker on the last day (``lifecycle.terminate``: status Terminated, the
   employment period closed with the reason, the ``worker_terminated`` signal — M-04-T03) unless
   they are already terminated on that day (another day is refused: rehire first or keep it);
2. creates the **offboarding checklist** at once (``checklists.instantiate``, idempotent — the
   signal's background job then finds it);
3. creates the **final pay**: a draft off-cycle *termination* run (N-02-T12) for the worker on the
   schedule they are paid on, period = the last day, pay date = the schedule's pay date of the
   pay period containing the last day (else the last day + 7 days), the bonus tax method; with
   the severance and pay in lieu of notice typed in the wizard (items ``severance`` and
   ``pay_in_lieu`` — the codes the ROE maps to 17C E00 / Y00). The **vacation payout** is not an
   option: employment standards require the balance to be paid; N-13 adds "Vacation pay on
   termination" (bank + the run's accrual) as soon as the worker joins the run (population hook)
   and again at each calculation — the wizard shows the bank. Regular earnings up to the last day
   stay in the regular run of that pay period (N-02 prorates a terminated worker to the last
   day), so nothing is paid twice. A draft termination run of the worker already there is
   reused (its typed severance and pay in lieu replaced); a run further along is left as it is;
4. creates the **ROE draft** (N-09 ``create_roe``: blocks prefilled from HR and payroll, block 16 =
   the reason chosen in step 1) unless one in draft or ready exists for this employment (its
   reason is updated while a draft); when blocks can't be prefilled (no pay schedule) the ROE isn't
   created and the answer names the blocks — the ROE form (``/payroll/roe/new?worker=``) finishes;
5. ticks the checklist's **access** ("System access revoked") and **equipment** tasks when the
   person says so in step 3; **self-service** ends ``SELF_SERVICE_DAYS`` (90) days after the last
   day — ``self_service_ends_on`` / ``self_service_allowed`` are the seam M-06 reads; tax slips
   stay available after that (they are documents of the worker, not self-service screens);
6. records ``people.worker.offboarded`` in the audit log (last day, reason code, the run and the
   ROE — no amounts).

The final pay and the ROE need their own permissions (``payroll.runs.prepare`` /
``payroll.roe.manage``) and products (``payroll.core.write`` / ``payroll.yearend.write``): without
them that part is skipped and reported (``skipped``), and the checklist's final-pay / ROE tasks
stay open for Payroll. Contractors are offboarded without a pay run or ROE (no source deductions,
no insurable employment).

``preview(worker, last_day)`` is the final-pay step's data: schedule, pay date, the regular run
covering the last day, the vacation bank and its estimated payout, timesheet hours after the last
day (the wireframe's "Check"), what exists already.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import models, transaction
from django.utils.translation import gettext as _

from numo9.audit.service import record
from numo9.tenancy.context import org_context

from .models import PeopleError, Worker, WorkerStatus, WorkerType

#: Self-service stays open this many days after the last day (M-04 card).
SELF_SERVICE_DAYS = 90
#: Final-pay pay date without a pay schedule: the last day + this many days.
DEFAULT_PAY_DELAY_DAYS = 7
SEVERANCE_CODE = "severance"
PAY_IN_LIEU_CODE = "pay_in_lieu"
RUNS_PREPARE = "payroll.runs.prepare"
ROE_MANAGE = "payroll.roe.manage"
PAYROLL_WRITE = "payroll.core.write"
ROE_WRITE = "payroll.yearend.write"
ZERO = Decimal("0.00")


@dataclass
class Plan:
    """What the person chose in the wizard."""

    last_day: dt.date
    reason_code: str
    note: str = ""
    pay_date: dt.date | None = None
    severance: Decimal = ZERO
    pay_in_lieu: Decimal = ZERO
    access_revoked: bool = False
    equipment_returned: bool = False
    create_roe: bool = True


@dataclass
class Result:
    worker: Worker
    checklist: Any = None
    run: Any = None
    run_created: bool = False
    roe: Any = None
    roe_created: bool = False
    roe_missing: list[str] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)
    ticked: list[str] = field(default_factory=list)


# ---- self-service (seam for M-06) ----------------------------------------------------------------


def self_service_ends_on(worker: Any) -> dt.date | None:
    """The last day the worker can use self-service (None while employed)."""
    if worker.status != WorkerStatus.TERMINATED or worker.termination_date is None:
        return None
    ends: dt.date = worker.termination_date + dt.timedelta(days=SELF_SERVICE_DAYS)
    return ends


def self_service_allowed(worker: Any, day: dt.date) -> bool:
    """May the worker still sign in to self-service on ``day``? (slips stay in their documents)"""
    if worker.status == WorkerStatus.DRAFT:
        return False
    ends = self_service_ends_on(worker)
    return ends is None or day <= ends


# ---- reference -----------------------------------------------------------------------------------


def reasons() -> list[dict[str, Any]]:
    """The active ROE reason codes (block 16) for step 1."""
    from numo9.roe.models import ROEReasonCode

    return [
        {"code": r.code, "group": r.group, "name": r.name, "needs_comment": r.needs_comment}
        for r in ROEReasonCode.objects.filter(active=True).order_by("sort", "code")
    ]


def _reason(code: str) -> Any:
    from numo9.roe.models import ROEReasonCode

    found = ROEReasonCode.objects.filter(code=(code or "").strip().upper(), active=True).first()
    if found is None:
        raise PeopleError.on(
            "reason_code",
            _("Choose the reason for the Record of Employment (Service Canada code)."),
            "people.offboarding.reason",
        )
    return found


# ---- what exists ---------------------------------------------------------------------------------


def schedule_of(worker: Any, day: dt.date) -> Any:
    from numo9.payroll.population import pay_on

    pay = pay_on(worker, None, day)
    if pay is None:
        from numo9.payroll.run_models import WorkerPay

        pay = (
            WorkerPay.objects.filter(worker=worker, deleted_at__isnull=True)
            .order_by("-effective_from")
            .first()
        )
    return pay.schedule if pay is not None else None


def default_pay_date(worker: Any, last_day: dt.date) -> dt.date:
    """The schedule's pay date of the pay period containing the last day (else last day + 7)."""
    from numo9.payroll.periods import period_containing

    schedule = schedule_of(worker, last_day)
    if schedule is None:
        return last_day + dt.timedelta(days=DEFAULT_PAY_DELAY_DAYS)
    period = period_containing(schedule, last_day)
    return max(period.pay_date, last_day)


def final_runs(worker: Any) -> models.QuerySet[Any]:
    """The worker's termination runs that aren't voided or discarded, latest first."""
    from numo9.payroll.models import PayRun, PayRunStatus, PayRunType

    return (
        PayRun.objects.filter(
            run_type=PayRunType.TERMINATION,
            deleted_at__isnull=True,
            lines__worker=worker,
        )
        .exclude(status=PayRunStatus.VOIDED)
        .order_by("-pay_date", "-id")
        .distinct()
    )


def open_roe(worker: Any) -> Any:
    """The worker's ROE in draft or ready for the current employment, if any."""
    from numo9.roe.models import ROE, ROEStatus

    return (
        ROE.objects.filter(
            worker=worker,
            deleted_at__isnull=True,
            status__in=(ROEStatus.DRAFT, ROEStatus.READY),
            last_day_paid__gte=worker.hire_date,
        )
        .order_by("-created_at", "-id")
        .first()
    )


def regular_run_covering(worker: Any, day: dt.date) -> Any:
    from numo9.payroll.models import PayRun, PayRunStatus, PayRunType

    return (
        PayRun.objects.filter(
            run_type=PayRunType.REGULAR,
            deleted_at__isnull=True,
            period_start__lte=day,
            period_end__gte=day,
            schedule=schedule_of(worker, day),
        )
        .exclude(status=PayRunStatus.VOIDED)
        .first()
    )


def vacation_bank(worker: Any, day: dt.date) -> dict[str, Any] | None:
    """The vacation policy's bank on ``day`` (dollars and days), or None without one."""
    from numo9.holidays.vacation import vacation_policy
    from numo9.leave.ledger import balance

    policy = vacation_policy(worker, day)
    if policy is None:
        return None
    bank = balance(worker, policy, as_of=day)
    return {
        "policy": policy.name,
        "amount": max(Decimal(bank.amount), ZERO).quantize(Decimal("0.01")),
        "days": Decimal(bank.days).normalize(),
    }


def hours_after(worker: Any, day: dt.date) -> Decimal:
    """Timesheet hours (J-02, recorded) dated after the last day."""
    from numo9.payroll.timesheet_import import user_of
    from numo9.timesheets.models import RECORDED_STATUSES, TimeEntry

    user = user_of(worker)
    if user is None:
        return ZERO
    minutes = TimeEntry.objects.filter(
        user=user,
        status__in=RECORDED_STATUSES,
        date__gt=day,
        minutes__isnull=False,
        deleted_at__isnull=True,
    ).aggregate(total=models.Sum("minutes"))["total"]
    return (Decimal(minutes or 0) / 60).quantize(Decimal("0.01"))


def preview(worker: Any, last_day: dt.date) -> dict[str, Any]:
    """The final-pay step's data (module docstring)."""
    schedule = schedule_of(worker, last_day) if worker.type == WorkerType.EMPLOYEE else None
    regular = regular_run_covering(worker, last_day) if schedule is not None else None
    existing = final_runs(worker).first()
    return {
        "employee": worker.type == WorkerType.EMPLOYEE,
        "schedule": {"id": str(schedule.public_id), "name": schedule.name} if schedule else None,
        "pay_date": default_pay_date(worker, last_day),
        "regular_run": {"id": str(regular.public_id), "number": regular.number}
        if regular is not None
        else None,
        "vacation": vacation_bank(worker, last_day) if worker.type == WorkerType.EMPLOYEE else None,
        "hours_after_last_day": hours_after(worker, last_day),
        "final_run": run_ref(existing),
        "self_service_ends_on": last_day + dt.timedelta(days=SELF_SERVICE_DAYS),
    }


def run_ref(run: Any) -> dict[str, Any] | None:
    if run is None:
        return None
    return {
        "id": str(run.public_id),
        "number": run.number,
        "status": run.status,
        "pay_date": run.pay_date,
    }


def roe_ref(roe: Any) -> dict[str, Any] | None:
    if roe is None:
        return None
    return {
        "id": str(roe.public_id),
        "status": roe.status,
        "reason": roe.reason.code if roe.reason_id else "",
        "due_on": roe.due_on,
    }


# ---- completing ----------------------------------------------------------------------------------


def _allowed(user: Any, organisation: Any, permission: str, feature: str) -> str:
    """ "" when ``user`` may do it, else why not (``permission`` / ``feature``)."""
    from numo9.catalogue.entitlements import get_resolver
    from numo9.rbac.resolver import has_perm

    if not get_resolver().allows(organisation, feature):
        return "feature"
    if user is None or not has_perm(user, organisation, permission):
        return "permission"
    return ""


def _terminate(worker: Worker, plan: Plan, reason: Any) -> Worker:
    from .lifecycle import terminate

    text = f"{reason.code} · {reason.name_en}"
    if plan.note.strip():
        text = f"{text} — {plan.note.strip()}"
    if worker.status == WorkerStatus.TERMINATED:
        if worker.termination_date != plan.last_day:
            raise PeopleError.on(
                "last_day",
                _(
                    "%(worker)s is already terminated on %(day)s. Keep that last day, or rehire "
                    "and terminate again to change it."
                ),
                "people.offboarding.terminated",
                worker=worker.display_name,
                day=worker.termination_date.isoformat() if worker.termination_date else "",
            )
        return worker
    if worker.status == WorkerStatus.DRAFT:
        raise PeopleError.on(
            "status",
            _("A draft worker was never hired: archive the record instead of offboarding it."),
            "people.offboarding.draft",
        )
    return terminate(worker, plan.last_day, text)


def _final_run(worker: Worker, plan: Plan, user: Any) -> tuple[Any, bool]:
    from numo9.payroll.models import PayItemKind, PayRunStatus, PayRunType
    from numo9.payroll.offcycle import create_off_cycle_run
    from numo9.payroll.runs import add_item

    existing = final_runs(worker).first()
    created = False
    if existing is not None and existing.status != PayRunStatus.DRAFT:
        return existing, False
    if existing is None:
        pay_date = plan.pay_date or default_pay_date(worker, plan.last_day)
        existing = create_off_cycle_run(
            worker.organisation,
            PayRunType.TERMINATION,
            pay_date,
            workers=[worker],
            schedule=schedule_of(worker, plan.last_day),
            period_start=plan.last_day,
            period_end=plan.last_day,
            note=_("Final pay — %(worker)s, last day %(day)s")
            % {"worker": worker.display_name, "day": plan.last_day.isoformat()},
            user=user,
        )
        created = True
    line = existing.lines.get(worker=worker)
    line.items.filter(code__in=(SEVERANCE_CODE, PAY_IN_LIEU_CODE), manual=True).delete()
    for code, amount, label in (
        (SEVERANCE_CODE, plan.severance, _("Severance pay")),
        (PAY_IN_LIEU_CODE, plan.pay_in_lieu, _("Pay in lieu of notice")),
    ):
        if amount and amount > 0:
            add_item(
                line,
                kind=PayItemKind.EARNING,
                code=code,
                amount=Decimal(amount).quantize(Decimal("0.01")),
                description=label,
                manual=True,
            )
    existing.refresh_from_db()
    return existing, created


def _roe(worker: Worker, reason: Any, user: Any) -> tuple[Any, bool, list[str]]:
    from numo9.roe.models import ROEStatus
    from numo9.roe.prefill import create_roe, prefill

    existing = open_roe(worker)
    if existing is not None:
        if existing.status == ROEStatus.DRAFT and existing.reason_id != reason.pk:
            existing.reason = reason
            existing.save()
        return existing, False, []
    values = prefill(worker, user=user)["values"]
    missing = [
        name
        for name in ("pay_period_type", "first_day_worked", "last_day_paid", "final_pay_period_end")
        if not values.get(name)
    ]
    if missing:
        return None, False, missing
    return create_roe(worker, {"reason": reason}, user=user), True, []


def _tick(checklist: Any, code: str, user: Any) -> bool:
    from .checklist_models import ItemStatus
    from .checklists import complete_item

    if checklist is None:
        return False
    item = checklist.items.filter(code=code, deleted_at__isnull=True).first()
    if item is None or item.status != ItemStatus.OPEN:
        return False
    complete_item(item, user, _("Confirmed in the offboarding wizard."))
    return True


def complete(worker: Worker, plan: Plan, user: Any) -> Result:
    """Run the wizard's action (module docstring)."""
    from .checklist_models import ChecklistKind
    from .checklists import instantiate

    organisation = worker.organisation
    with org_context(organisation), transaction.atomic():
        reason = _reason(plan.reason_code)
        if reason.needs_comment and not plan.note.strip():
            raise PeopleError.on(
                "note",
                _("Reason %(reason)s needs an explanation: add a note."),
                "people.offboarding.note_required",
                reason=reason.code,
            )
        if plan.severance < 0 or plan.pay_in_lieu < 0:
            raise PeopleError.on(
                "severance", _("Enter amounts of 0.00 or more."), "people.offboarding.amount"
            )
        if plan.pay_date is not None and plan.pay_date < plan.last_day:
            raise PeopleError.on(
                "pay_date",
                _("The final pay date can't be before the last day."),
                "people.offboarding.pay_date",
            )
        worker = _terminate(worker, plan, reason)
        result = Result(worker=worker)
        result.checklist = instantiate(worker, ChecklistKind.OFFBOARDING, plan.last_day)
        employee = worker.type == WorkerType.EMPLOYEE
        if not employee:
            result.skipped["final_pay"] = "contractor"
            result.skipped["roe"] = "contractor"
        else:
            why = _allowed(user, organisation, RUNS_PREPARE, PAYROLL_WRITE)
            if why:
                result.skipped["final_pay"] = why
            else:
                result.run, result.run_created = _final_run(worker, plan, user)
            why = (
                "not_requested"
                if not plan.create_roe
                else _allowed(user, organisation, ROE_MANAGE, ROE_WRITE)
            )
            if why:
                result.skipped["roe"] = why
            else:
                result.roe, result.roe_created, result.roe_missing = _roe(worker, reason, user)
        if plan.access_revoked and _tick(result.checklist, "access", user):
            result.ticked.append("access")
        if plan.equipment_returned and _tick(result.checklist, "equipment", user):
            result.ticked.append("equipment")
        record(
            "people.worker.offboarded",
            obj=worker,
            actor=user,
            meta={
                "last_day": plan.last_day.isoformat(),
                "reason_code": reason.code,
                "final_run": str(result.run.public_id) if result.run is not None else "",
                "roe": str(result.roe.public_id) if result.roe is not None else "",
                "skipped": sorted(result.skipped),
            },
        )
        return result
