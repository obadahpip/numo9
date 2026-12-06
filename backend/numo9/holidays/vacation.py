"""Vacation pay from pay runs (N-13-T07 …): the accrual of each posted run into the M-03 balance.

**Vacationable earnings** (``vacationable_earnings(line)``) — the line's earnings whose
treatment is *vacationable* (N-03 flags: regular salary and hours, overtime, commission,
statutory holiday pay, retroactive pay…; a discretionary bonus or a taxable benefit is not), never
the vacation pay itself.

**The policy** (``vacation_policy(worker, day)``) — the worker's active vacation ``LeavePolicy``
that accrues each pay period (a percentage of earnings, or hours per hour worked), M-03's
``policies_for`` rules: organisation-wide, federal, or the province of employment that day. None
→ the worker accrues nothing from pay runs (vacation granted yearly, or no policy).

**The accrual** (``accrual_for(run, line)`` → ``VacationAccrual``; a preview, nothing written) —
the entitlement of the policy on the **period's last day** (M-03 ``entitlement``: the rule of the
jurisdiction for the years of service, never below it): ``amount`` = vacation % × vacationable
earnings, rounded half-up to the cent, and the hours of vacation time = hours worked × % (per
hour worked: hours × the policy's rate, no dollars).

**Posting** — ``post_run_vacation(run)`` is called when a run **becomes posted** (a ``post_save``
receiver on ``PayRun`` registered in ``HolidaysConfig.ready``: no change to the payroll posting
service): for every line, one ``accrual`` entry through ``numo9.leave.accrual.accrue_period``
with ``earnings`` = the vacationable earnings, dated the period end, source key
``payrun:<run id>`` — so the $ balance of the vacation policy is Σ % × vacationable earnings of
the posted runs, and a run posts its accrual once however often it is saved. Regular, bonus,
termination and correction runs accrue (a correction with negative vacationable earnings accrues
nothing). When a run is **voided** by its reversal run (N-02-T11), ``reverse_run_vacation`` adds
one adjustment per entry the run posted, with the opposite sign and the reason "Pay run … reversed"
(source key ``payrun:<run id>:void:<entry id>``): the ledger is append-only, so a reversal is a
new entry, never a deletion.

**Payout** (N-13-T08) — ``payout_for(run, line)`` → ``VacationPayout``; the calculator
``apply_vacation_pay(run, line)`` (registered after N-03's pay items and the statutory holiday
pay, before the employer contributions and the bases, so vacation pay is taxable, pensionable and
insurable like wages) replaces the line's generated ``vacation_pay`` item with it. The policy's
``vacation_pay_mode`` decides, and termination wins:

- **on termination** — a termination run, or a regular run in which the worker's termination
  date falls: everything left in the balance (as at the period end) + this run's accrual is paid
  ("Vacation pay on termination"); posting removes the whole dollar balance and the remaining days;
- **each period** (``each_period``) — the run's accrual is paid on the stub
  ("Vacation pay 4 % of 2,615.38"); regular, bonus and termination runs. A worker with an N-03
  ``vacation_pay`` pay item keeps it instead (no double payment);
- **when taken** (``when_taken``, regular runs) — the vacation days taken in the period (approved
  vacation requests, working days per M-03) are paid from the bank: bank $ × days taken ÷ days in
  the bank (the balance the day before the period starts; all of it when the days taken use the
  bank up). A **salaried** employee's salary continues during vacation, so the salary for those
  days (the regular salary ÷ the working days of the period × days taken) counts as vacation
  pay: only the top-up above it is a stub line, while the bank is reduced by the whole share.

At posting (after the accrual) one ``payout`` entry (source key ``payrun:<id>:payout``) removes
what was paid: the payout's ledger amount + any other ``vacation_pay`` item on the line (typed by
a person, or an N-03 pay item); on termination, the whole dollar balance and the remaining days.
Correction and reversal runs pay nothing out (the reversal negates the run's entries).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils.translation import gettext as _

CENT = Decimal("0.01")
HOURS = Decimal("0.01")
HUNDRED = Decimal("100")
ZERO = Decimal("0")
#: The vacation pay item code (N-03 system type ``vacation_pay``).
VACATION_PAY_CODE = "vacation_pay"


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def source_key(run: Any) -> str:
    """The idempotency key of a run's accrual entry (M-03 ledger ``source_key``)."""
    return f"payrun:{run.pk}"


# ---- what accrues --------------------------------------------------------------------------------


def vacationable_earnings(line: Any, *, exclude_codes: frozenset[str] = frozenset()) -> Decimal:
    """Σ the line's vacationable earnings (module docstring); ``exclude_codes`` leaves more codes
    out (the stat-holiday integration leaves out the items it is replacing)."""
    from numo9.payroll.item_seed import ensure_system_item_types
    from numo9.payroll.models import PayItemKind, PayItemType
    from numo9.payroll.treatment import treatment_of

    ensure_system_item_types(line.organisation)  # the treatment of untyped items (lazy, once)
    by_code = {
        row.code: row
        for row in PayItemType.objects.filter(
            organisation_id=line.organisation_id, deleted_at__isnull=True
        )
    }
    total = ZERO
    skipped = {VACATION_PAY_CODE, *exclude_codes}
    for item in line.items.select_related("item_type"):
        if item.kind != PayItemKind.EARNING or item.code in skipped:
            continue
        if treatment_of(item, by_code).vacationable:
            total += Decimal(item.amount)
    return money(total)


def vacation_policy(worker: Any, day: dt.date) -> Any:
    """The worker's vacation policy accruing each pay period on ``day`` (module docstring)."""
    from numo9.leave.accrual import policies_for
    from numo9.leave.models import AccrualMethod, LeaveType

    for policy in policies_for(worker, day, LeaveType.VACATION):
        if policy.accrual_method in (AccrualMethod.PER_PERIOD_PCT, AccrualMethod.PER_HOUR):
            return policy
    return None


@dataclass(frozen=True)
class VacationAccrual:
    """What a line accrues (module docstring). ``rate`` — the vacation % (per period) or hours
    of vacation per hour worked; ``amount`` — dollars (None for an hours-only policy)."""

    policy: Any
    rate: Decimal
    vacationable: Decimal
    amount: Decimal | None
    hours: Decimal
    years_of_service: int

    @property
    def formula(self) -> str:
        if self.amount is None:
            return f"{self.hours:,.2f} h"
        return f"{self.vacationable:,.2f} × {self.rate.normalize():f} % = {self.amount:,.2f}"


def hours_worked(line: Any) -> Decimal:
    """Hours the line pays as time worked (hourly pay and hours items); 0 for a salary."""
    return Decimal(line.hours or 0)


def accrual_for(run: Any, line: Any) -> VacationAccrual | None:
    """The line's accrual (module docstring); None when no vacation policy accrues per period."""
    from numo9.leave.accrual import entitlement
    from numo9.leave.models import AccrualMethod

    policy = vacation_policy(line.worker, run.period_end)
    if policy is None:
        return None
    granted = entitlement(policy, line.worker, run.period_end)
    vacationable = vacationable_earnings(line)
    hours = hours_worked(line)
    if policy.accrual_method == AccrualMethod.PER_PERIOD_PCT:
        if granted.pct is None:
            return None
        rate = Decimal(granted.pct)
        amount: Decimal | None = money(max(vacationable, ZERO) * rate / HUNDRED)
        accrued_hours = (hours * rate / HUNDRED).quantize(HOURS, ROUND_HALF_UP)
    else:
        if granted.per_hour is None:
            return None
        rate = Decimal(granted.per_hour)
        amount = None
        accrued_hours = (hours * rate).quantize(HOURS, ROUND_HALF_UP)
    return VacationAccrual(policy, rate, vacationable, amount, accrued_hours, granted.years)


# ---- posting -------------------------------------------------------------------------------------


def _accrues(run: Any) -> bool:
    from numo9.payroll.models import PayRunType

    return bool(run.run_type != PayRunType.REVERSAL)


def post_line_accrual(run: Any, line: Any, *, user: Any = None) -> Any:
    """Post one line's accrual entry (once: ``payrun:<id>``); None when nothing accrues."""
    from numo9.leave.accrual import accrue_period

    preview = accrual_for(run, line)
    if preview is None:
        return None
    earnings = preview.vacationable if preview.amount is not None else None
    if earnings is not None and earnings <= 0 and not preview.hours:
        return None
    return accrue_period(
        preview.policy,
        line.worker,
        period_start=run.period_start,
        period_end=run.period_end,
        hours_worked=hours_worked(line),
        earnings=max(earnings, ZERO) if earnings is not None else None,
        source_key=source_key(run),
        user=user,
    )


def post_run_vacation(run: Any, *, user: Any = None) -> int:
    """Post the accrual of every line of a posted run (module docstring); entries created."""
    from numo9.tenancy.context import org_context

    if not _accrues(run):
        return 0
    created = 0
    with org_context(run.organisation):
        for line in run.lines.select_related("worker").order_by("id"):
            posted = post_line_accrual(run, line, user=user)
            created += int(bool(posted is not None and posted.created))
            paid = post_line_payout(run, line, user=user)  # N-13-T08
            created += int(bool(paid is not None and paid.created))
    return created


def reverse_run_vacation(run: Any, *, user: Any = None) -> int:
    """Negate every entry a voided run posted (module docstring); adjustments created."""
    from numo9.leave.ledger import post
    from numo9.leave.models import EntryKind, LeaveEntry
    from numo9.tenancy.context import org_context

    key = source_key(run)
    created = 0
    with org_context(run.organisation):
        entries = LeaveEntry.objects.filter(
            organisation_id=run.organisation_id, source_key__startswith=key
        ).select_related("worker", "policy")
        for entry in entries.order_by("id"):
            if entry.source_key != key and not entry.source_key.startswith(f"{key}:"):
                continue  # payrun:12 must not match payrun:123
            if ":void:" in entry.source_key:
                continue
            posted = post(
                entry.worker,
                entry.policy,
                EntryKind.ADJUSTMENT,
                effective_date=entry.effective_date,
                days=-entry.days,
                hours=-entry.hours,
                amount=-entry.amount if entry.amount is not None else None,
                reason=_("%(run)s reversed") % {"run": str(run)},
                source_key=f"{key}:void:{entry.pk}",
                detail={"reverses": entry.pk, "run": str(run)},
                user=user,
            )
            created += int(posted.created)
    return created


# ---- payout (N-13-T08) -------------------------------------------------------------------------


@dataclass(frozen=True)
class VacationPayout:
    """What a line pays out (module docstring). ``item`` — the generated stub line (0: none);
    ``ledger`` — the dollars taken off the balance at posting (``item`` + the salary share of a
    salaried employee's vacation days; on termination the balance at posting time decides)."""

    mode: str  # "termination" | VacationPayMode
    item: Decimal
    ledger: Decimal
    days: Decimal = ZERO
    description: str = ""


TERMINATION = "termination"
DAY = dt.timedelta(days=1)


def terminated_in(run: Any, line: Any) -> bool:
    from numo9.payroll.models import PayRunType

    if run.run_type == PayRunType.TERMINATION:
        return True
    end = line.worker.termination_date
    return (
        run.run_type == PayRunType.REGULAR
        and end is not None
        and run.period_start <= end <= run.period_end
    )


def _has_pay_item(run: Any, line: Any) -> bool:
    """An N-03 ``vacation_pay`` pay item in force for the worker (it is paid instead)."""
    from django.db import models

    from numo9.payroll.models import WorkerPayItem

    return (
        WorkerPayItem.objects.filter(
            worker_id=line.worker_id,
            deleted_at__isnull=True,
            item_type__code=VACATION_PAY_CODE,
            effective_from__lte=run.period_end,
        )
        .filter(models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=run.period_start))
        .exists()
    )


def days_taken(run: Any, line: Any, policy: Any) -> Decimal:
    """Working days of approved vacation requests of ``policy`` inside the run's period."""
    from numo9.leave.models import LeaveRequest, RequestStatus
    from numo9.leave.requests import working_time

    total = ZERO
    requests = LeaveRequest.objects.filter(
        worker_id=line.worker_id,
        policy=policy,
        status=RequestStatus.APPROVED,
        start_date__lte=run.period_end,
        end_date__gte=run.period_start,
    )
    for request in requests.order_by("start_date", "id"):
        start, end = (
            max(request.start_date, run.period_start),
            min(request.end_date, run.period_end),
        )
        total += working_time(
            line.worker,
            policy,
            start,
            end,
            starts_afternoon=request.starts_afternoon and start == request.start_date,
            ends_morning=request.ends_morning and end == request.end_date,
        ).days
    return total


def _salary_for_days(run: Any, line: Any, days: Decimal) -> Decimal:
    """A salaried line's regular salary for ``days`` working days of the period."""
    from numo9.payroll.models import PayBasis, PayItemKind

    if line.pay_basis != PayBasis.SALARY or not days:
        return ZERO
    salary = sum(
        (
            Decimal(a)
            for a in line.items.filter(kind=PayItemKind.EARNING, code="salary").values_list(
                "amount", flat=True
            )
        ),
        ZERO,
    )
    from numo9.leave.working_days import count

    working = count(line.worker, run.period_start, run.period_end).days
    if not working or salary <= 0:
        return ZERO
    return money(salary / working * days)


def payout_for(run: Any, line: Any) -> VacationPayout | None:
    """The line's vacation payout (module docstring); None when nothing is paid out."""
    from numo9.leave.ledger import balance
    from numo9.leave.models import AccrualMethod, VacationPayMode
    from numo9.payroll.models import PayRunType

    if run.run_type in (PayRunType.CORRECTION, PayRunType.REVERSAL):
        return None
    policy = vacation_policy(line.worker, run.period_end)
    if policy is None or policy.accrual_method != AccrualMethod.PER_PERIOD_PCT:
        return None
    accrual = accrual_for(run, line)
    accrued = accrual.amount if accrual is not None and accrual.amount is not None else ZERO
    if terminated_in(run, line):
        bank = balance(line.worker, policy, as_of=run.period_end)
        total = money(max(bank.amount, ZERO) + accrued)
        return VacationPayout(
            TERMINATION,
            total,
            total,
            description=_("Vacation pay on termination"),
        )
    if policy.vacation_pay_mode == VacationPayMode.EACH_PERIOD:
        if not accrued or _has_pay_item(run, line):
            return None
        return VacationPayout(
            VacationPayMode.EACH_PERIOD,
            accrued,
            accrued,
            description=_("Vacation pay %(rate)s %% of %(base)s")
            % {"rate": f"{accrual.rate.normalize():f}", "base": f"{accrual.vacationable:,.2f}"}
            if accrual is not None
            else "",
        )
    if run.run_type != PayRunType.REGULAR:
        return None
    taken = days_taken(run, line, policy)
    if taken <= 0:
        return None
    bank = balance(line.worker, policy, as_of=run.period_start - DAY)
    if bank.amount <= 0:
        return None
    share = bank.amount if bank.days <= taken else money(bank.amount * taken / bank.days)
    top_up = max(share - _salary_for_days(run, line, taken), ZERO)
    return VacationPayout(
        VacationPayMode.WHEN_TAKEN,
        money(top_up),
        money(share),
        days=taken,
        description=_("Vacation pay for %(days)s days taken") % {"days": f"{taken.normalize():f}"},
    )


def _generated(line: Any) -> Any:
    from numo9.payroll.models import PayItemKind

    return line.items.filter(
        kind=PayItemKind.EARNING, code=VACATION_PAY_CODE, manual=False, source__isnull=True
    )


def apply_vacation_pay(run: Any, line: Any) -> None:
    """The calculator / population hook (module docstring): the generated vacation pay item."""
    from numo9.payroll.item_seed import display_name
    from numo9.payroll.models import PayItemKind, PayItemType, PayRunItem

    _generated(line).delete()
    payout = payout_for(run, line)
    if payout is None or payout.item <= 0:
        return
    kind = PayItemType.objects.filter(
        organisation_id=line.organisation_id, code=VACATION_PAY_CODE, deleted_at__isnull=True
    ).first()
    PayRunItem(
        organisation_id=line.organisation_id,
        line=line,
        kind=PayItemKind.EARNING,
        code=VACATION_PAY_CODE,
        item_type=kind,
        description=(payout.description or (display_name(kind) if kind else ""))[:200],
        quantity=payout.days or None,
        amount=payout.item,
        account=kind.gl_account if kind is not None else None,
        manual=False,
        sort=40,
    ).save()


def post_line_payout(run: Any, line: Any, *, user: Any = None) -> Any:
    """The payout entry of a posted line (module docstring); None when nothing was paid out."""
    from numo9.leave.ledger import balance, post
    from numo9.leave.models import EntryKind
    from numo9.payroll.models import PayItemKind

    if run.run_type in ("correction", "reversal"):
        return None
    policy = vacation_policy(line.worker, run.period_end)
    if policy is None:
        return None
    others = sum(
        (
            Decimal(a)
            for a in line.items.filter(kind=PayItemKind.EARNING, code=VACATION_PAY_CODE)
            .exclude(manual=False, source__isnull=True)
            .values_list("amount", flat=True)
        ),
        ZERO,
    )
    payout = payout_for(run, line)
    days = ZERO
    if payout is not None and payout.mode == TERMINATION:
        left = balance(line.worker, policy)  # the accrual of this run is in it now
        amount = max(left.amount, ZERO)
        days = max(left.days, ZERO)
    else:
        amount = (payout.ledger if payout is not None else ZERO) + max(others, ZERO)
    if amount <= 0 and days <= 0:
        return None
    return post(
        line.worker,
        policy,
        EntryKind.PAYOUT,
        effective_date=run.period_end,
        days=-days,
        amount=-money(amount),
        source_key=f"{source_key(run)}:payout",
        detail={
            "mode": payout.mode if payout is not None else "item",
            "run": str(run),
            "days_taken": f"{payout.days}" if payout is not None else "0",
        },
        user=user,
    )


def on_run_saved(sender: Any, instance: Any, created: bool = False, **kwargs: Any) -> None:
    """``post_save`` receiver on ``PayRun`` (module docstring): posted → accrue; voided →
    reverse. Both are idempotent (source keys), so repeated saves change nothing."""
    from numo9.payroll.models import PayRunStatus

    if kwargs.get("raw"):
        return
    if instance.status == PayRunStatus.POSTED:
        post_run_vacation(instance)
    elif instance.status == PayRunStatus.VOIDED:
        reverse_run_vacation(instance)


__all__ = [
    "VACATION_PAY_CODE",
    "VacationAccrual",
    "VacationPayout",
    "accrual_for",
    "apply_vacation_pay",
    "payout_for",
    "on_run_saved",
    "post_run_vacation",
    "reverse_run_vacation",
    "source_key",
    "vacation_policy",
    "vacationable_earnings",
]
