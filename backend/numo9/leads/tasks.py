"""Background jobs of lead capture (discovered by Celery): daily retention (Q-02-T09)."""

from __future__ import annotations

from typing import Any

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .retention import apply_retention

RETENTION_JOB = "numo9.leads.retention"


@platform_job(name=RETENTION_JOB, queue=DEFAULT)
def retention_job() -> dict[str, Any]:
    return apply_retention()
