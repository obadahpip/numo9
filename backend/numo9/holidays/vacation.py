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
    "accrual_for",
    "on_run_saved",
    "post_run_vacation",
    "reverse_run_vacation",
    "source_key",
    "vacation_policy",
    "vacationable_earnings",
]
