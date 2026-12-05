"""Assignments: who holds which position and reports to whom, over time (M-02-T05 / T06).

- ``assign(worker, position, manager, effective_from, primary=True)`` — a new assignment from
  that day. For a primary one, the current primary assignment ends the day before (same start
  day: it is replaced); a start before the current primary's start is refused
  (``people.assignment.backdated`` — history is edited, not rewritten). Secondary assignments
  simply add a row. Every row is validated (``WorkerAssignment.clean`` and, from M-02-T06, the
  manager chain).
- ``primary_on(worker, day)`` — the primary assignment in force that day (``None`` if none).
- ``history(worker)`` — every assignment, newest first.
- ``reports_to(worker, day)`` / ``chain_on(worker, day)`` — the manager and the chain above on a
  day (M-02-T06), from primary assignments.
- ``check_manager(worker, manager, start, end)`` — no loops: the manager must not report, directly
  or not, to the worker on any day the new line is in force (checked on the start day and every
  later day the reporting graph changes); ``WorkerAssignment.clean`` calls it for primary lines.
"""

from __future__ import annotations

import datetime as dt

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from .models import PeopleError, Position, Worker, WorkerAssignment


def primary_on(worker: Worker, day: dt.date) -> WorkerAssignment | None:
    from django.db.models import Q

    found: WorkerAssignment | None = (
        WorkerAssignment.objects.filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=day),
            worker=worker,
            is_primary=True,
            deleted_at__isnull=True,
            effective_from__lte=day,
        )
        .select_related("position", "position__department", "manager")
        .first()
    )
    return found


def history(worker: Worker) -> list[WorkerAssignment]:
    return list(
        WorkerAssignment.objects.filter(worker=worker, deleted_at__isnull=True)
        .select_related("position", "position__department", "manager")
        .order_by("-effective_from", "-is_primary")
    )


@transaction.atomic
def assign(
    worker: Worker,
    position: Position,
    manager: Worker | None,
    effective_from: dt.date,
    *,
    primary: bool = True,
) -> WorkerAssignment:
    if primary:
        current = (
            WorkerAssignment.objects.select_for_update()
            .filter(worker=worker, is_primary=True, deleted_at__isnull=True)
            .order_by("-effective_from")
            .first()
        )
        if current is not None and effective_from < current.effective_from:
            raise PeopleError.on(
                "effective_from",
                _("A change can't start before the current assignment (%(start)s)."),
                "people.assignment.backdated",
                start=current.effective_from.isoformat(),
            )
        if current is not None and (
            current.effective_to is None or current.effective_to >= effective_from
        ):
            if current.effective_from == effective_from:
                current.soft_delete()  # replaced on its first day
            else:
                current.effective_to = effective_from - dt.timedelta(days=1)
                current.save(update_fields=["effective_to", "updated_at"])
    row = WorkerAssignment(
        organisation_id=worker.organisation_id,
        worker=worker,
        position=position,
        manager=manager,
        is_primary=primary,
        effective_from=effective_from,
    )
    row.full_clean()
    row.save()
    return row


# ---- reporting lines (M-02-T06) --------------------------------------------------------------


def reports_to(worker: Worker, day: dt.date) -> Worker | None:
    """The worker's manager on ``day``: the manager of their primary assignment then."""
    current = primary_on(worker, day)
    return current.manager if current is not None else None


def chain_on(worker: Worker, day: dt.date) -> list[Worker]:
    """Managers from the nearest up to the top on ``day`` (bounded: a loop in bad data stops)."""
    limit = Worker._base_manager.filter(organisation_id=worker.organisation_id).count()
    chain: list[Worker] = []
    seen = {worker.pk}
    current = reports_to(worker, day)
    while current is not None and current.pk not in seen and len(chain) <= limit:
        chain.append(current)
        seen.add(current.pk)
        current = reports_to(current, day)
    return chain


def _change_days(organisation_id: int, start: dt.date, end: dt.date | None) -> list[dt.date]:
    """``start`` and every later day a primary assignment starts (the reporting graph only
    changes on those days), up to ``end``."""
    days = WorkerAssignment.objects.filter(
        organisation_id=organisation_id,
        is_primary=True,
        deleted_at__isnull=True,
        effective_from__gt=start,
    )
    if end is not None:
        days = days.filter(effective_from__lte=end)
    later = sorted(set(days.values_list("effective_from", flat=True)))
    return [start, *later]


def check_manager(
    worker: Worker, manager: Worker | None, start: dt.date, end: dt.date | None = None
) -> None:
    """Refuse ``manager`` for ``worker`` from ``start`` if the manager reports — directly or
    not — to the worker on any day the new line would be in force (``people.assignment.loop``)."""
    if manager is None:
        return
    if manager.pk == worker.pk:
        raise PeopleError.on(
            "manager", _("A worker can't be their own manager."), "people.assignment.self"
        )
    for day in _change_days(worker.organisation_id, start, end):
        if any(boss.pk == worker.pk for boss in chain_on(manager, day)):
            raise PeopleError.on(
                "manager",
                _(
                    "%(manager)s reports to %(worker)s — choosing them as manager would make a "
                    "loop."
                ),
                "people.assignment.loop",
                manager=manager.display_name,
                worker=worker.display_name,
            )
