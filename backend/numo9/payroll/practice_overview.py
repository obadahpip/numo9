"""Payroll due across a practice's assigned organisations (N-10-T03).

``payroll_overview(user, practice, today)`` answers the practice "Payroll" view (wireframe 510)
and the V-04 tile: one ``OrgPayroll`` per organisation the user runs payroll for.

**Which organisations** (``organisations_for``) — only those reached **through the practice**
(A-01 / V-02), never any other way:

- the user is an active (not suspended) member of ``practice``;
- the organisation is **actively** assigned to the practice and the member is one of its assigned
  staff, or reaches it through one of the practice's groups (V-02) — practice-wide roles (practice
  admins) every organisation the practice serves;
- the access resolver (A-01-T05) still lets the user in, the user holds ``payroll.runs.view``
  there (A-03 — for a payroll specialist through the organisation's practice payroll access,
  N-10-T02) and the organisation's package includes Payroll (``payroll.core.read``, U-03).

An unassigned organisation, an inactive assignment, another practice's client or an organisation
the user only belongs to as a member never appears (property-tested). Nothing is cached: a
revoked assignment drops out on the next call.

**Due** (per active pay schedule, N-02 periods): the periods paid from ``LOOKBACK_DAYS`` ago on,
skipping those whose regular run is posted or paid (and those paid before the schedule existed);
the first one left is the schedule's **next** pay: ``overdue`` when its pay date has passed,
``due`` when it is within ``DUE_DAYS`` (14), else ``upcoming``. Its regular run (if any, voided
ones ignored) gives the run's number and status (draft, calculated, submitted = awaiting
approval, approved). The organisation's state is its most urgent schedule; ``no_schedule``
without one. **Remittance due** (N-07): the first unpaid remittance with a balance whose due date
is passed or within ``DUE_DAYS``. ``open_off_cycle`` counts bonus / termination / correction runs
not yet posted.

Rows are sorted by urgency: overdue, awaiting approval, due (soonest first), upcoming, no
schedule — then by name.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from django.db.models import QuerySet
from django.utils import timezone

from numo9.catalogue.entitlements import get_resolver
from numo9.rbac.resolver import has_perm
from numo9.tenancy.access import PRACTICE_WIDE_ROLES, accessible_organisations
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, Practice, PracticeAssignment, PracticeMember

from .permissions import RUNS_VIEW

DUE_DAYS = 14
LOOKBACK_DAYS = 31
FEATURE = "payroll.core.read"

OVERDUE, DUE, UPCOMING, NO_SCHEDULE = "overdue", "due", "upcoming", "no_schedule"
STATES: tuple[str, ...] = (OVERDUE, DUE, UPCOMING, NO_SCHEDULE)
#: Run statuses still to finish (a regular run of the due period in one of them is "in progress").
OPEN_STATUSES: tuple[str, ...] = ("draft", "calculated", "submitted", "approved")
DONE_STATUSES: frozenset[str] = frozenset({"posted", "paid"})


@dataclass(frozen=True)
class ScheduleDue:
    schedule_id: str
    schedule_name: str
    frequency: str
    period_start: dt.date
    period_end: dt.date
    pay_date: dt.date
    state: str
    run: dict[str, str] | None  # {"id", "number", "status"}


@dataclass
class OrgPayroll:
    organisation: Organisation
    schedules: list[ScheduleDue] = field(default_factory=list)
    remittance: dict[str, Any] | None = None
    open_off_cycle: int = 0

    @property
    def next(self) -> ScheduleDue | None:
        """The most urgent schedule's next pay."""
        if not self.schedules:
            return None
        return min(self.schedules, key=_urgency_of_schedule)

    @property
    def state(self) -> str:
        nxt = self.next
        return nxt.state if nxt is not None else NO_SCHEDULE

    @property
    def awaiting_approval(self) -> bool:
        return any(s.run is not None and s.run["status"] == "submitted" for s in self.schedules)

    @property
    def payroll_due(self) -> bool:
        return self.state in (OVERDUE, DUE)

    @property
    def remittance_due(self) -> bool:
        return self.remittance is not None

    @property
    def due(self) -> bool:
        """Counted by the V-04 tile: payroll due (or overdue) or a remittance due."""
        return self.payroll_due or self.remittance_due


def _urgency_of_schedule(item: ScheduleDue) -> tuple[int, int, dt.date]:
    awaiting = 0 if item.run is not None and item.run["status"] == "submitted" else 1
    return (STATES.index(item.state), awaiting, item.pay_date)


def urgency(row: OrgPayroll) -> tuple[int, dt.date, str]:
    """Sort key: overdue, awaiting approval, due soonest, upcoming, no schedule; then name."""
    state = row.state
    if state == OVERDUE:
        rank = 0
    elif row.awaiting_approval:
        rank = 1
    else:
        rank = {DUE: 2, UPCOMING: 3, NO_SCHEDULE: 4}[state]
    nxt = row.next
    return (rank, nxt.pay_date if nxt else dt.date.max, row.organisation.name.lower())


# ---- which organisations ---------------------------------------------------------------------


def practice_organisation_ids(user: Any, practice: Practice, *, mine: bool = False) -> set[int]:
    """Organisations the user reaches through ``practice`` (assignment or group; practice-wide
    roles: every active client unless ``mine`` — "my organisations", V-04), still accessible to
    them."""
    if user is None or not user.is_authenticated or not user.is_active:
        return set()
    member = PracticeMember.objects.filter(
        practice=practice, user=user, suspended_at__isnull=True
    ).first()
    if member is None:
        return set()
    active = set(
        PracticeAssignment.objects.filter(practice=practice, active=True).values_list(
            "organisation_id", flat=True
        )
    )
    if member.role in PRACTICE_WIDE_ROLES and not mine:
        reached = active
    else:
        from numo9.workspace.dashboard import member_organisations

        reached = member_organisations(member) & active
    if not reached:
        return set()
    allowed = accessible_organisations(user).filter(pk__in=reached).values_list("pk", flat=True)
    return set(allowed)


def organisations_for(
    user: Any, practice: Practice, *, mine: bool = False, among: set[int] | None = None
) -> list[Organisation]:
    """The organisations whose payroll the user runs for ``practice`` (module docstring);
    ``among`` narrows the candidates first (the V-04 tile: the directory rows with Payroll)."""
    ids = practice_organisation_ids(user, practice, mine=mine)
    if among is not None:
        ids &= among
    resolver = get_resolver()
    found: QuerySet[Organisation] = Organisation.objects.filter(pk__in=ids).order_by("name", "pk")
    return [
        org for org in found if has_perm(user, org, RUNS_VIEW.key) and resolver.allows(org, FEATURE)
    ]


# ---- what is due ------------------------------------------------------------------------------


def _schedule_due(schedule: Any, today: dt.date) -> ScheduleDue | None:
    from .models import PayRun, PayRunType
    from .periods import upcoming

    since = today - dt.timedelta(days=LOOKBACK_DAYS)
    created = timezone.localdate(schedule.created_at) if schedule.created_at else since
    candidates = upcoming(schedule, since, count=16)
    if not candidates:
        return None
    runs = {
        (run.period_start, run.period_end): run
        for run in PayRun.objects.filter(
            schedule=schedule,
            run_type=PayRunType.REGULAR,
            period_start__in=[p.start for p in candidates],
            deleted_at__isnull=True,
        ).exclude(status="voided")
    }
    for period in candidates:
        run = runs.get((period.start, period.end))
        if run is not None and run.status in DONE_STATUSES:
            continue
        if period.pay_date < today and period.pay_date < created:
            continue  # paid before the schedule existed: not this organisation's to catch up
        if period.pay_date < today:
            state = OVERDUE
        elif period.pay_date <= today + dt.timedelta(days=DUE_DAYS):
            state = DUE
        else:
            state = UPCOMING
        return ScheduleDue(
            schedule_id=str(schedule.public_id),
            schedule_name=schedule.name,
            frequency=schedule.frequency,
            period_start=period.start,
            period_end=period.end,
            pay_date=period.pay_date,
            state=state,
            run=(
                {"id": str(run.public_id), "number": run.number, "status": run.status}
                if run is not None
                else None
            ),
        )
    return None


def _remittance_due(today: dt.date) -> dict[str, Any] | None:
    try:
        from numo9.remittances.models import Remittance
    except ImportError:  # pragma: no cover — the remittances app is installed with payroll
        return None
    horizon = today + dt.timedelta(days=DUE_DAYS)
    for remittance in (
        Remittance.objects.filter(deleted_at__isnull=True, due_date__lte=horizon)
        .exclude(status="paid")
        .order_by("due_date", "agency", "period_start")
    ):
        balance = remittance.balance
        if balance > 0:
            return {
                "id": str(remittance.public_id),
                "agency": remittance.agency,
                "period_start": remittance.period_start,
                "period_end": remittance.period_end,
                "due_date": remittance.due_date,
                "amount": balance,
                "overdue": remittance.due_date < today,
            }
    return None


def org_payroll(organisation: Organisation, today: dt.date) -> OrgPayroll:
    """What is due in one organisation (module docstring)."""
    from .models import OFF_CYCLE_TYPES, PayRun, PaySchedule

    row = OrgPayroll(organisation=organisation)
    with org_context(organisation):
        for schedule in PaySchedule.objects.filter(active=True, deleted_at__isnull=True):
            item = _schedule_due(schedule, today)
            if item is not None:
                row.schedules.append(item)
        row.remittance = _remittance_due(today)
        row.open_off_cycle = PayRun.objects.filter(
            run_type__in=sorted(OFF_CYCLE_TYPES),
            status__in=OPEN_STATUSES,
            deleted_at__isnull=True,
        ).count()
    row.schedules.sort(key=_urgency_of_schedule)
    return row


def payroll_overview(
    user: Any,
    practice: Practice,
    today: dt.date | None = None,
    *,
    mine: bool = False,
    among: set[int] | None = None,
) -> list[OrgPayroll]:
    """Every organisation the user runs payroll for in ``practice``, most urgent first
    (``mine``: only those assigned to them, for practice-wide roles too; ``among``: only these
    organisation ids)."""
    today = today or timezone.localdate()
    found = organisations_for(user, practice, mine=mine, among=among)
    rows = [org_payroll(org, today) for org in found]
    rows.sort(key=urgency)
    return rows
