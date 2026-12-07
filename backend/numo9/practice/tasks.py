"""Background jobs of practice management (discovered by Celery): the daily recurring-engagement
generator (O-02-T09, ``numo9.practice.recurring``) and the daily document request reminders
(O-03-T08, ``numo9.practice.reminders``)."""

from __future__ import annotations

from typing import Any

from django.utils import timezone

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

RECURRING_JOB = "numo9.practice.recurring_engagements"
REMINDERS_JOB = "numo9.practice.request_reminders"


@platform_job(name=RECURRING_JOB, queue=DEFAULT)
def recurring_engagements_job() -> dict[str, Any]:
    from .recurring import generate_due

    return generate_due(timezone.localdate())


@platform_job(name=REMINDERS_JOB, queue=DEFAULT)
def request_reminders_job() -> dict[str, Any]:
    from .reminders import send_due_reminders

    return send_due_reminders(timezone.localdate())


__all__ = ["recurring_engagements_job", "request_reminders_job"]
