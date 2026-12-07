"""Workload data for the practice home (O-06-T11, V-04 workload widget).

``counts(ctx, members)`` — per practice member, their **open** tasks (to do, doing, waiting on
client) and how many of those are **overdue** (due before today in the task's organisation's time
zone): computed from the same rows and the same rule as the task list
(``tasks_api.visible_tasks`` for the viewer — the practice's own tasks and those of the clients the
viewer may access — and ``tasks_api.is_overdue``), so a member's numbers equal the list opened by
the widget's drill-down ``/p/<practice>/tasks?staff=<user>&view=list&open=yes`` (status to do,
doing, waiting). Registered in ``numo9.workspace.widgets`` from ``PracticeConfig.ready``.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from django.utils import timezone

from .models import TaskStatus

OPEN_STATUSES = (TaskStatus.TODO, TaskStatus.DOING, TaskStatus.WAITING)


def counts(ctx: Any, members: list[Any]) -> dict[int, tuple[int, int]]:
    from .tasks_api import is_overdue, visible_tasks

    now = getattr(ctx, "now", None) or timezone.now()
    rows = (
        visible_tasks(ctx.practice, ctx.user)
        .filter(status__in=OPEN_STATUSES, assignee__in=[m.pk for m in members])
        .select_related("organisation")
    )
    opened: Counter[int] = Counter()
    overdue: Counter[int] = Counter()
    for task in rows:
        key = int(task.assignee_id)  # type: ignore[arg-type]
        opened[key] += 1
        if is_overdue(task, now):
            overdue[key] += 1
    return {key: (opened[key], overdue[key]) for key in opened}


def register() -> None:
    from numo9.workspace.widgets import register_task_counter

    register_task_counter(counts)
