"""Worker status lifecycle (M-01-T06).

    draft ──activate──▶ active ◀──return──┐
                          │  └──leave──▶ on_leave
                          └──terminate──▶ terminated ◀──terminate── (on_leave)
    terminated ──rehire──▶ active   (a new EmploymentPeriod; earlier periods kept)

- ``activate`` opens the first employment period from the hire date;
- ``start_leave`` / ``end_leave`` keep the period open (leave isn't a termination);
- ``terminate(day, reason)`` sets ``termination_date`` (not before the period's start) and closes
  the open period on that day. A terminated worker can't be added to a regular pay run after that
  date (N-02 reads ``termination_date``; an off-cycle termination run is allowed);
- ``rehire(day)`` — after the last period's end: new period, ``hire_date`` = the rehire day,
  ``termination_date`` cleared, status active; the SIN is checked again (another active worker may
  hold it now).

Anything else is refused with ``people.status.transition`` naming both states.
Hire (activate, rehire) and termination send ``numo9.people.signals`` (M-04-T03 checklists).
``allowed(worker)`` lists the targets the profile's Status menu offers.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.security.scrubbing import scrub_text

from .models import EmploymentPeriod, PeopleError, Worker, WorkerStatus
from .signals import worker_hired, worker_terminated

S = WorkerStatus
TRANSITIONS: dict[str, frozenset[str]] = {
    S.DRAFT: frozenset({S.ACTIVE}),
    S.ACTIVE: frozenset({S.ON_LEAVE, S.TERMINATED}),
    S.ON_LEAVE: frozenset({S.ACTIVE, S.TERMINATED}),
    S.TERMINATED: frozenset({S.ACTIVE}),
}


def allowed(worker: Worker) -> list[str]:
    return sorted(TRANSITIONS.get(worker.status, frozenset()))


def _require(worker: Worker, target: str) -> None:
    if target not in TRANSITIONS.get(worker.status, frozenset()):
        raise PeopleError.on(
            "status",
            _("A worker can't go from %(current)s to %(target)s."),
            "people.status.transition",
            current=S(worker.status).label,
            target=S(target).label,
        )


def open_period(worker: Worker) -> EmploymentPeriod | None:
    found: EmploymentPeriod | None = EmploymentPeriod.objects.filter(
        worker=worker, end_date__isnull=True
    ).first()
    return found


def periods(worker: Worker) -> list[EmploymentPeriod]:
    return list(EmploymentPeriod.objects.filter(worker=worker).order_by("start_date"))


def _save(worker: Worker) -> Worker:
    worker.full_clean()
    worker.save()
    return worker


@transaction.atomic
def activate(worker: Worker) -> Worker:
    _require(worker, S.ACTIVE)
    if worker.status != S.DRAFT:
        raise PeopleError.on(
            "status", _("Only a draft worker is activated."), "people.status.transition"
        )
    worker.status = S.ACTIVE
    _save(worker)
    if open_period(worker) is None:
        EmploymentPeriod.objects.create(
            organisation_id=worker.organisation_id, worker=worker, start_date=worker.hire_date
        )
    worker_hired.send(sender=Worker, worker=worker, day=worker.hire_date)  # M-04-T03
    return worker


@transaction.atomic
def start_leave(worker: Worker) -> Worker:
    if worker.status != S.ACTIVE:
        _require(worker, S.ON_LEAVE)
    worker.status = S.ON_LEAVE
    return _save(worker)


@transaction.atomic
def end_leave(worker: Worker) -> Worker:
    if worker.status != S.ON_LEAVE:
        raise PeopleError.on(
            "status",
            _("A worker can't go from %(current)s to %(target)s."),
            "people.status.transition",
            current=S(worker.status).label,
            target=S.ACTIVE.label,
        )
    worker.status = S.ACTIVE
    return _save(worker)


@transaction.atomic
def terminate(worker: Worker, day: dt.date, reason: str = "") -> Worker:
    _require(worker, S.TERMINATED)
    period = open_period(worker)
    start = period.start_date if period else worker.hire_date
    if day < start:
        raise PeopleError.on(
            "termination_date",
            _("The termination date can't be before the hire date (%(hire)s)."),
            "people.worker.termination_before_hire",
            hire=start.isoformat(),
        )
    worker.status = S.TERMINATED
    worker.termination_date = day
    _save(worker)
    if period is not None:
        period.end_date = day
        # Free text: a SIN or bank number typed here is never stored (M-01-T07).
        period.termination_reason = scrub_text(reason)[:200]
        period.save(update_fields=["end_date", "termination_reason", "updated_at"])
    worker_terminated.send(sender=Worker, worker=worker, day=day, reason=reason)  # M-04-T03
    return worker


@transaction.atomic
def rehire(worker: Worker, day: dt.date) -> Worker:
    if worker.status != S.TERMINATED:
        raise PeopleError.on(
            "status",
            _("Only a terminated worker can be rehired."),
            "people.status.transition",
        )
    last = EmploymentPeriod.objects.filter(worker=worker).order_by("-start_date").first()
    ended = last.end_date if last and last.end_date else worker.termination_date
    if ended is not None and day <= ended:
        raise PeopleError.on(
            "hire_date",
            _("A rehire starts after the last day of employment (%(end)s)."),
            "people.status.rehire_overlap",
            end=ended.isoformat(),
        )
    worker.status = S.ACTIVE
    worker.hire_date = day
    worker.termination_date = None
    _save(worker)  # the SIN is checked again here (uniqueness among active workers)
    EmploymentPeriod.objects.create(
        organisation_id=worker.organisation_id, worker=worker, start_date=day
    )
    worker_hired.send(sender=Worker, worker=worker, day=day)  # M-04-T03
    return worker


ACTIONS: dict[str, Callable[..., Worker]] = {
    "activate": activate,
    "start_leave": start_leave,
    "end_leave": end_leave,
    "terminate": terminate,
    "rehire": rehire,
}


def transition(worker: Worker, action: str, **arguments: Any) -> Worker:
    """Run one named action (the API's ``POST …/status``)."""
    if action not in ACTIONS:
        raise PeopleError.on("action", _("Unknown status action."), "people.status.action")
    return ACTIONS[action](worker, **arguments)
