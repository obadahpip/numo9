"""Departments as a tracking dimension on journal lines (M-02-T07, gap 46).

Journal lines carry tracking as ``{category: option}`` (C-01 / C-03; reports filter with
``numo9.reports.parameters.tracking_filter``). People owns the category **"department"**: each
department's ``tracking_option`` (its code by default) is an option, so

- ``department_tracking(worker, day)`` → ``{"department": "WHS"}`` — what a payroll journal line for
  the worker's pay on that day carries (the department of their primary position then; ``{}``
  without one). N-05 posts payroll with it; any other poster may use it too;
- ``tracking_options()`` → the options with their labels (``WHS · Warehouse``) for report filters
  and line pickers, archived departments marked;
- once journal lines use an option, the department's ``tracking_option`` can't change
  (``people.department.tracking_in_use``): reports keep grouping old and new lines together. The
  code and the name may change freely.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from .assignments import primary_on
from .models import Department, Worker

CATEGORY = "department"


def department_of(worker: Worker, day: dt.date) -> Department | None:
    current = primary_on(worker, day)
    return current.position.department if current is not None else None


def department_tracking(worker: Worker, day: dt.date) -> dict[str, str]:
    found = department_of(worker, day)
    return {CATEGORY: found.tracking_option} if found is not None else {}


def tracking_options(include_archived: bool = False) -> list[dict[str, Any]]:
    rows = Department.objects.all()
    if not include_archived:
        rows = rows.filter(deleted_at__isnull=True)
    return [
        {
            "category": CATEGORY,
            "value": d.tracking_option,
            "label": f"{d.code} · {d.name}",
            "archived": d.deleted_at is not None,
        }
        for d in rows.order_by("code")
    ]


def option_in_use(organisation_id: int, option: str) -> bool:
    from numo9.ledger.models import JournalLine

    return JournalLine.objects.filter(
        organisation_id=organisation_id, **{f"tracking__{CATEGORY}": option}
    ).exists()
