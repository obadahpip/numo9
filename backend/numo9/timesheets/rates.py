"""Rate resolution (J-02-T03): the billing and cost rates of a time entry.

- **rate** (billed per hour) — the **task**'s rate, else the **project**'s hourly rate, else the
  **person**'s default rate (``PersonRate.rate``), else none. ``source`` says which one
  (``RateSource``: task, project, person, none). A rate of 0.00 is a rate (free work), not a gap.
- **cost rate** (what an hour costs) — the person's ``PersonRate.cost_rate``, else none: the
  project's time at cost (J-01 P&L) is approved hours × cost rate.

``apply_rates(entry)`` writes both on an entry that is still editable (draft or rejected); a
submitted entry keeps the rates it was submitted with, and approved time is recorded at them.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from .models import EDITABLE_STATUSES, PersonRate, RateSource, TimeEntry


@dataclass(frozen=True)
class ResolvedRate:
    rate: Decimal | None
    cost_rate: Decimal | None
    source: str


def person_rate(organisation: Any, user: Any) -> PersonRate | None:
    found: PersonRate | None = PersonRate._base_manager.filter(
        organisation=organisation, user=user, deleted_at__isnull=True
    ).first()
    return found


def resolve_rate(project: Any, task: Any, user: Any) -> ResolvedRate:
    """The rates of time by ``user`` on ``project`` / ``task`` (module docstring)."""
    person = person_rate(project.organisation_id, user)
    cost = person.cost_rate if person is not None else None
    if task is not None and task.rate is not None:
        return ResolvedRate(Decimal(task.rate), cost, RateSource.TASK)
    if project.hourly_rate is not None:
        return ResolvedRate(Decimal(project.hourly_rate), cost, RateSource.PROJECT)
    if person is not None and person.rate is not None:
        return ResolvedRate(Decimal(person.rate), cost, RateSource.PERSON)
    return ResolvedRate(None, cost, RateSource.NONE)


def apply_rates(entry: TimeEntry) -> TimeEntry:
    """Set the entry's rates from its project, task and person (only while it is editable)."""
    if entry.status not in EDITABLE_STATUSES:
        return entry
    task = entry.task if entry.task_id is not None else None
    resolved = resolve_rate(entry.project, task, entry.user)
    entry.rate, entry.cost_rate, entry.rate_source = (
        resolved.rate,
        resolved.cost_rate,
        resolved.source,
    )
    return entry
