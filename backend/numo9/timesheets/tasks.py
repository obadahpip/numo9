"""Background jobs of timesheets (discovered by Celery): the overnight timer guard (J-02-T11)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .reminders import JOB, remind_long_timers


@platform_job(name=JOB, queue=DEFAULT, atomic=False)
def timer_reminders() -> int:
    """Every 15 minutes (beat): timers running 10 hours get their one reminder. Not atomic: each
    timer commits with its reminder stamp, so a crash midway never sends one twice."""
    return remind_long_timers()


__all__ = ["timer_reminders"]
