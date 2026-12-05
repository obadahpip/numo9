"""Reversal runs (N-02-T11): a posted pay run is corrected by negating it fully, never edited.

``reverse(run, user, reason, date=None)`` → the reversal run, in one transaction under a row lock
on the original:

- only a **posted or paid** run (``payroll.run.not_posted``), never a reversal itself
  (``payroll.run.reversal_of_reversal``), and once (``payroll.run.already_reversed``); a reason is
  required (``payroll.run.reason_required``);
- the reversal journal is the ledger's mirror of the run's journal (C-02 ``reverse``: debits ↔
  credits, same contacts and tracking, ``reversal_of`` the original) dated ``date`` — the
  original pay date by default — and checked against the Payroll lock date on that day
  (``PayrollLocked`` with the payroll wording); the two journals net to zero in every account;
- the **reversal run** (type ``reversal``, ``reverses`` = the original, same schedule and period,
  pay date = the reversal date, note = the reason) holds every line and item of the original with
  the amounts negated, is posted with the reversal journal at once, and its totals are the
  original's negated;
- the original becomes **voided** (``voided_at``): its regular pay period is free again, so a
  corrected run can be prepared for it.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.orgsettings.locks import check_lock
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from . import runs as machine
from .audit import record
from .models import (
    POSTED_STATUSES,
    PayRun,
    PayRunItem,
    PayRunLine,
    PayRunStatus,
    PayRunType,
)
from .posting import PayrollLocked


def _negate_lines(original: PayRun, reversal: PayRun) -> None:
    for line in original.lines.prefetch_related("items").order_by("id"):
        copy = PayRunLine(
            organisation_id=original.organisation_id,
            run=reversal,
            worker_id=line.worker_id,
            province=line.province,
            department_id=line.department_id,
            tracking=dict(line.tracking or {}),
            pay_basis=line.pay_basis,
            rate=line.rate,
            hours=-line.hours,
            days_in_period=line.days_in_period,
            days_paid=line.days_paid,
        )
        copy.save()
        PayRunItem.objects.bulk_create(
            [
                PayRunItem(
                    organisation_id=original.organisation_id,
                    line=copy,
                    kind=item.kind,
                    code=item.code,
                    description=item.description,
                    quantity=-item.quantity if item.quantity is not None else None,
                    rate=item.rate,
                    amount=-item.amount,
                    account_id=item.account_id,
                    manual=item.manual,
                    sort=item.sort,
                )
                for item in line.items.all()
            ]
        )
        copy.recompute()
        copy.save()


def reverse(run: PayRun, user: Any, reason: str, *, date: dt.date | None = None) -> PayRun:
    """Negate a posted run (module docstring); returns the reversal run."""
    from numo9.ledger.services import reverse as reverse_entry

    person = machine.person(user)
    text = " ".join((reason or "").split())
    if len(text) < machine.MIN_REASON:
        raise machine.PayRunRefused(
            _("Say why the pay run is reversed (at least %(min)d characters)."),
            code="payroll.run.reason_required",
            params={"min": machine.MIN_REASON},
        )
    with org_context(run.organisation), transaction.atomic():
        original = machine.locked(run)
        if original.run_type == PayRunType.REVERSAL:
            raise machine.PayRunRefused(
                _("%(run)s is itself a reversal: it can't be reversed. Prepare a new run."),
                code="payroll.run.reversal_of_reversal",
                params={"run": str(original)},
            )
        if PayRun._base_manager.filter(reverses=original).exists():
            raise machine.PayRunRefused(
                _("%(run)s is already reversed."),
                code="payroll.run.already_reversed",
                params={"run": str(original)},
            )
        if original.status not in POSTED_STATUSES or original.journal is None:
            raise machine.PayRunRefused(
                _(
                    "%(run)s isn't posted, so there is nothing to reverse. Send it back or "
                    "discard it instead."
                ),
                code="payroll.run.not_posted",
                params={"run": str(original)},
            )
        day = date or original.pay_date
        violation = check_lock(original.organisation, LockModule.PAYROLL, day, person)
        if violation is not None:
            raise PayrollLocked(violation)
        entry = reverse_entry(
            original.journal,
            date=day,
            narration=_("Reversal of %(run)s: %(reason)s") % {"run": str(original), "reason": text},
            user=person,
            module=LockModule.PAYROLL,
        )
        now = timezone.now()
        reversal = PayRun(
            organisation_id=original.organisation_id,
            schedule_id=original.schedule_id,
            run_type=PayRunType.REVERSAL,
            tax_method=original.tax_method,
            period_start=original.period_start,
            period_end=original.period_end,
            pay_date=day,
            note=text[:500],
            reverses=original,
            status=PayRunStatus.POSTED,
            journal=entry,
            posting_key=f"payroll.reversal:{original.public_id}",
            calculated_at=now,
            posted_at=now,
            posted_by=person,
            created_by=person,
        )
        reversal.save()
        _negate_lines(original, reversal)
        reversal.recompute_totals()
        reversal.save()
        record(
            reversal,
            "reversal_posted",
            None,
            person,
            reverses=original.number,
            journal=entry.number,
            reason=text,
        )
        machine._move(
            original,
            PayRunStatus.VOIDED,
            actor=person,
            meta={"reversal": reversal.number, "journal": entry.number, "reason": text},
            voided_at=now,
        )
        return reversal
