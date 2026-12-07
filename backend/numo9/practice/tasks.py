"""Background jobs of practice management (discovered by Celery): the daily recurring-engagement
generator (O-02-T09, ``numo9.practice.recurring``)."""

from __future__ import annotations

from typing import Any

from django.utils import timezone

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

RECURRING_JOB = "numo9.practice.recurring_engagements"


@platform_job(name=RECURRING_JOB, queue=DEFAULT)
def recurring_engagements_job() -> dict[str, Any]:
    from .recurring import generate_due

    return generate_due(timezone.localdate())


__all__ = ["recurring_engagements_job"]
