"""Entering time (J-02-T07, T08): create, change and delete entries, and set a week-grid cell.

- ``create_entry`` — a draft, its rates resolved (J-02-T03); the T05 rules run on save;
- ``update_entry`` — only an editable entry (draft or rejected): a submitted entry is waiting for
  approval and an approved one needs an approver's unapprove first
  (``timesheets.entry.not_editable``). Editing a rejected entry sends it back to Draft. A running
  timer's project, task, notes and billable flag change; its time comes when it stops;
- ``delete_entry`` — an editable entry, soft deleted (lock dates apply);
- ``set_cell`` — the week grid's cell (person, project, task, billable, day) takes a new total:
  the difference is added to (or taken from) the cell's latest editable entries, a cell set to 0
  removes them; submitted and approved time in the cell can't be taken away here
  (``timesheets.cell.below_fixed``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import EDITABLE_STATUSES, TimeEntry, TimeEntryStatus, TimesheetError
from .rates import apply_rates
from .workflow import reopen_rejected

#: The fields a person sets on an entry.
ENTRY_FIELDS = ("project", "task", "date", "minutes", "billable", "notes")


def not_editable(entry: TimeEntry) -> TimesheetError:
    if entry.status in (TimeEntryStatus.APPROVED, TimeEntryStatus.BILLED):
        message = _(
            "This time is approved, so it can't be changed. Ask an approver to unapprove it first."
        )
    else:
        message = _("This time is waiting for approval, so it can't be changed now.")
    return TimesheetError.on("status", message, "timesheets.entry.not_editable")


def create_entry(organisation: Any, actor: Any, user: Any, values: dict[str, Any]) -> TimeEntry:
    with org_context(organisation), transaction.atomic():
        entry = TimeEntry(organisation=organisation, user=user, created_by=actor)
        for name in ENTRY_FIELDS:
            if name in values:
                setattr(entry, name, values[name])
        apply_rates(entry)
        entry.save()
        return entry


def update_entry(entry: TimeEntry, values: dict[str, Any]) -> TimeEntry:
    with org_context(entry.organisation), transaction.atomic():
        locked = TimeEntry._base_manager.select_for_update().get(pk=entry.pk)
        if locked.status not in EDITABLE_STATUSES:
            raise not_editable(locked)
        for name in ENTRY_FIELDS:
            if name not in values:
                continue
            if name in ("minutes", "date") and locked.is_running:
                raise TimesheetError.on(
                    name,
                    _("The timer is running: stop it to set its time."),
                    "timesheets.entry.running",
                )
            setattr(locked, name, values[name])
        moved = values.get("project") is not None and "task" not in values
        task = locked.task if locked.task_id is not None else None
        if moved and task is not None and task.project_id != locked.project_id:
            locked.task = None  # a task of the old project doesn't follow it
        reopen_rejected(locked)
        apply_rates(locked)
        locked.save()
        return locked


def delete_entry(entry: TimeEntry) -> None:
    with org_context(entry.organisation), transaction.atomic():
        locked = TimeEntry._base_manager.select_for_update().get(pk=entry.pk)
        if locked.status not in EDITABLE_STATUSES:
            raise not_editable(locked)
        locked.soft_delete()


def cell_entries(
    organisation: Any, user: Any, project: Any, task: Any, day: dt.date, billable: bool
) -> list[TimeEntry]:
    rows = TimeEntry._base_manager.filter(
        organisation=organisation,
        user=user,
        project=project,
        task=task,
        date=day,
        billable=billable,
        deleted_at__isnull=True,
        timer_started_at__isnull=True,
    ).order_by("pk")
    return list(rows)


def set_cell(
    organisation: Any,
    actor: Any,
    user: Any,
    *,
    project: Any,
    task: Any,
    day: dt.date,
    billable: bool,
    minutes: int,
) -> list[TimeEntry]:
    """Make the cell's total ``minutes`` (module docstring); the cell's entries after it."""
    if minutes < 0:
        raise TimesheetError.on(
            "minutes", _("Enter a time of zero or more."), "timesheets.entry.minutes_positive"
        )
    with org_context(organisation), transaction.atomic():
        rows = cell_entries(organisation, user, project, task, day, billable)
        locked = list(
            TimeEntry._base_manager.select_for_update()
            .filter(pk__in=[r.pk for r in rows])
            .order_by("pk")
        )
        fixed = sum(e.minutes or 0 for e in locked if e.status not in EDITABLE_STATUSES)
        editable = [e for e in locked if e.status in EDITABLE_STATUSES]
        if minutes < fixed:
            raise TimesheetError.on(
                "minutes",
                _("%(fixed)s of this day is submitted or approved and can't be taken away here.")
                % {"fixed": f"{fixed // 60}:{fixed % 60:02d}"},
                "timesheets.cell.below_fixed",
            )
        delta = minutes - fixed - sum(e.minutes or 0 for e in editable)
        if delta > 0:
            if editable:
                target = editable[-1]
                target.minutes = (target.minutes or 0) + delta
                reopen_rejected(target)
                apply_rates(target)
                target.save()
            else:
                create_entry(
                    organisation,
                    actor,
                    user,
                    {
                        "project": project,
                        "task": task,
                        "date": day,
                        "minutes": delta,
                        "billable": billable,
                    },
                )
        elif delta < 0:
            remove = -delta
            for target in reversed(editable):
                if remove <= 0:
                    break
                current = target.minutes or 0
                if current <= remove:
                    target.soft_delete()
                    remove -= current
                else:
                    target.minutes = current - remove
                    reopen_rejected(target)
                    apply_rates(target)
                    target.save()
                    remove = 0
        return cell_entries(organisation, user, project, task, day, billable)
