"""Assignments: who holds which position and reports to whom, over time (M-02-T05 / T06).

- ``assign(worker, position, manager, effective_from, primary=True)`` — a new assignment from
  that day. For a primary one, the current primary assignment ends the day before (same start
  day: it is replaced); a start before the current primary's start is refused
  (``people.assignment.backdated`` — history is edited, not rewritten). Secondary assignments
  simply add a row. Every row is validated (``WorkerAssignment.clean`` and, from M-02-T06, the
  manager chain).
- ``primary_on(worker, day)`` — the primary assignment in force that day (``None`` if none).
- ``history(worker)`` — every assignment, newest first.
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
