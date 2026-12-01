"""Approved time at cost in the project P&L (J-02 → J-01-T05).

``approved_time_cost(project_ids, date_from, date_to)`` is registered in
``numo9.projects.pnl.TIME_COST_SOURCES``: per project, Σ minutes ÷ 60 × cost rate of the **approved
and billed** entries dated in the range — each entry counted once, whatever happens to it later
(an unapproved entry leaves the figure until it is approved again). Entries without a cost rate
count 0.00; drafts, submitted and rejected time don't count.
"""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal

from .models import RECORDED_STATUSES, TimeEntry

CENT = Decimal("0.01")


def approved_time_cost(
    project_ids: list[int], date_from: dt.date | None, date_to: dt.date | None
) -> dict[int, Decimal]:
    rows = TimeEntry.objects.filter(
        project_id__in=project_ids,
        status__in=RECORDED_STATUSES,
        deleted_at__isnull=True,
        minutes__isnull=False,
        cost_rate__isnull=False,
    )
    if date_from is not None:
        rows = rows.filter(date__gte=date_from)
    if date_to is not None:
        rows = rows.filter(date__lte=date_to)
    out: dict[int, Decimal] = {}
    for project_id, minutes, cost_rate in rows.values_list("project_id", "minutes", "cost_rate"):
        value = Decimal(cost_rate) * Decimal(minutes) / Decimal(60)
        out[project_id] = out.get(project_id, Decimal(0)) + value
    return {pk: value.quantize(CENT, ROUND_HALF_UP) for pk, value in out.items()}
