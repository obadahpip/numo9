"""Off-cycle pay runs (N-02-T12): bonus, termination and correction runs.

``create_off_cycle_run(organisation, run_type, pay_date, …)`` creates a draft off-cycle run:

- ``run_type`` — bonus, termination or correction (``payroll.run.not_off_cycle`` otherwise);
- **never uses up a regular pay period**: the "one regular run per schedule and period" rule
  ignores off-cycle runs, so they may cover the same days as a regular run, before or after it;
- ``schedule`` — optional; when given, N-04 annualises with its periods a year (T4127 *P*);
- period — ``period_start`` / ``period_end``, the pay date alone by default;
- ``tax_method`` — **flagged for N-04**: bonus and termination runs default to the T4127 bonus
  (non-periodic) method for their lump sums; a correction run to the periodic method; either can
  be set explicitly. ``calculation_flags(run)`` is what N-04's engine reads;
- ``note`` — what the run is for; required for a correction (``payroll.run.note_required``);
- ``workers`` — added by hand (``population.add_worker``), without generated regular pay: the
  amounts are entered as items (bonus, retroactive pay, vacation pay payout, severance…). A
  termination run takes only workers with a termination date (``payroll.run.not_terminated``);
  contractors are never paid through a pay run.

The run then follows the same lifecycle as a regular one (calculate, submit, approve, post).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import OFF_CYCLE_TYPES, PayRun, PayRunType, PaySchedule, TaxMethod
from .population import add_worker
from .runs import PayRunRefused, person

#: The default income-tax method per off-cycle type.
DEFAULT_TAX_METHOD: dict[str, str] = {
    PayRunType.BONUS: TaxMethod.BONUS,
    PayRunType.TERMINATION: TaxMethod.BONUS,
    PayRunType.CORRECTION: TaxMethod.PERIODIC,
}


def calculation_flags(run: PayRun) -> dict[str, Any]:
    """What the statutory engine (N-04) needs to know about the run's kind."""
    return {
        "run_type": run.run_type,
        "off_cycle": run.is_off_cycle,
        "bonus_method": run.tax_method == TaxMethod.BONUS,
        "periods_per_year": run.schedule.periods_per_year if run.schedule is not None else None,
    }


def create_off_cycle_run(
    organisation: Any,
    run_type: str,
    pay_date: dt.date,
    *,
    workers: Iterable[Any] = (),
    schedule: PaySchedule | None = None,
    period_start: dt.date | None = None,
    period_end: dt.date | None = None,
    tax_method: str | None = None,
    note: str = "",
    user: Any = None,
) -> PayRun:
    """A draft off-cycle run with its workers (module docstring)."""
    if run_type not in OFF_CYCLE_TYPES:
        raise PayRunRefused(
            _("Choose bonus, termination or correction for an off-cycle pay run."),
            code="payroll.run.not_off_cycle",
        )
    text = " ".join((note or "").split())
    if run_type == PayRunType.CORRECTION and not text:
        raise PayRunRefused(
            _("Say what the correction run corrects (which run, which amounts)."),
            code="payroll.run.note_required",
        )
    with org_context(organisation), transaction.atomic():
        run = PayRun(
            organisation=organisation,
            schedule=schedule,
            run_type=run_type,
            tax_method=tax_method or DEFAULT_TAX_METHOD[run_type],
            period_start=period_start or pay_date,
            period_end=period_end or period_start or pay_date,
            pay_date=pay_date,
            note=text[:500],
            created_by=person(user),
        )
        run.full_clean()
        run.save()
        for worker in workers:
            if run_type == PayRunType.TERMINATION and worker.termination_date is None:
                raise PayRunRefused(
                    _(
                        "%(worker)s has no termination date: a termination run pays final "
                        "amounts to people who are leaving. Terminate them first."
                    ),
                    code="payroll.run.not_terminated",
                    params={"worker": str(worker)},
                )
            add_worker(run, worker)
        run.refresh_from_db()
        return run
