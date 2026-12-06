"""Import approved timesheet hours into a pay run (N-02-T16, gap-51: approved timesheet hours
appear on the draft run).

``import_timesheets(run, user)`` — for every line of a draft or calculated run, the **approved**
(or already billed) J-02 time entries of the worker's person dated in the run's period are summed
(minutes → hours, to the cent of an hour):

- an **hourly** employee's regular hours become those hours (the regular-pay item ``hourly`` =
  hours × the line's rate, marked typed so re-population keeps it; ``line.hours`` follows);
- a **salaried** employee's hours are reported but change no pay (salary isn't paid by the hour);
- a worker without a person to read time from, or with no approved time in the period, is
  reported and left as it was.

Re-importing replaces the hours (idempotent); the run becomes stale when calculated (the edit
rules of ``numo9.payroll.runs``).

**Worker → person seam**: time entries belong to users; a worker is linked to one through
``WORKER_USER`` — the organisation member whose sign-in email is the worker's email (case
ignored) until self-service (M-06) adds an explicit link and registers it with
``register_worker_user``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import models, transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from . import runs as machine
from .models import PayBasis, PayItemKind, PayRun, PayRunItem, PayRunLine
from .population import REGULAR_CODES

CENT = Decimal("0.01")

#: ``lookup(worker) -> user | None`` — the person whose time entries are the worker's.
WorkerUser = Callable[[Any], Any]


def _member_with_email(worker: Any) -> Any:
    from numo9.tenancy.models import OrganisationMember

    email = (worker.email or "").strip()
    if not email:
        return None
    member = (
        OrganisationMember.objects.filter(
            organisation_id=worker.organisation_id, user__email__iexact=email
        )
        .select_related("user")
        .first()
    )
    return member.user if member is not None else None


WORKER_USER: list[WorkerUser] = [_member_with_email]


def register_worker_user(lookup: WorkerUser) -> None:
    """Self-service (M-06) registers the explicit worker ↔ user link here."""
    WORKER_USER[:] = [lookup]


def user_of(worker: Any) -> Any:
    return WORKER_USER[0](worker)


@dataclass(frozen=True)
class Imported:
    line: str
    worker: str
    action: str  # imported | salaried | no_time | no_user
    hours: str
    entries: int

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def approved_minutes(user: Any, run: PayRun) -> tuple[int, int]:
    """(minutes, entries) of the user's approved or billed time in the run's period."""
    from numo9.timesheets.models import RECORDED_STATUSES, TimeEntry

    found = TimeEntry.objects.filter(
        user=user,
        status__in=RECORDED_STATUSES,
        date__gte=run.period_start,
        date__lte=run.period_end,
        minutes__isnull=False,
        deleted_at__isnull=True,
    ).aggregate(minutes=models.Sum("minutes"), entries=models.Count("id"))
    return int(found["minutes"] or 0), int(found["entries"] or 0)


def _set_hours(line: PayRunLine, hours: Decimal) -> None:
    rate = Decimal(line.rate or 0)
    amount = (hours * rate).quantize(CENT, rounding=ROUND_HALF_UP)
    code = REGULAR_CODES[PayBasis.HOURLY]
    regular = line.items.filter(kind=PayItemKind.EARNING, code=code).first()
    if regular is None:
        machine.add_item(
            line,
            kind=PayItemKind.EARNING,
            code=code,
            amount=amount,
            quantity=hours,
            rate=rate,
            description=_("Approved timesheet hours"),
        )
    else:
        machine.change_item(
            regular,
            quantity=hours,
            rate=rate,
            amount=amount,
            description=_("Approved timesheet hours"),
        )
        PayRunItem.objects.filter(pk=regular.pk).update(manual=True)
    PayRunLine.objects.filter(pk=line.pk).update(hours=hours)


def import_timesheets(run: PayRun, user: Any = None) -> list[Imported]:
    """Bring the period's approved timesheet hours into the run (module docstring)."""
    report: list[Imported] = []
    with org_context(run.organisation), transaction.atomic():
        current = machine.locked(run)
        machine.assert_editable(current)
        lines = list(
            current.lines.select_related("worker").order_by(
                "worker__legal_last_name", "worker__legal_first_name", "id"
            )
        )
        for line in lines:
            person = user_of(line.worker)
            name = line.worker.display_name
            if person is None:
                report.append(Imported(str(line.public_id), name, "no_user", "0.00", 0))
                continue
            minutes, entries = approved_minutes(person, current)
            hours = (Decimal(minutes) / Decimal(60)).quantize(CENT, rounding=ROUND_HALF_UP)
            if not entries:
                action = "no_time"
            elif line.pay_basis != PayBasis.HOURLY:
                action = "salaried"
            else:
                _set_hours(line, hours)
                action = "imported"
            report.append(Imported(str(line.public_id), name, action, f"{hours:.2f}", entries))
    return report
