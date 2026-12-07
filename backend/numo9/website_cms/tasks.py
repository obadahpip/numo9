"""Background jobs of the website CMS (discovered by Celery): the every-minute scheduled
publishing (Q-03-T06) and the revalidation webhook (Q-03-T09)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .revalidation import revalidate
from .scheduler import publish_due

PUBLISH_JOB = "numo9.website_cms.publish_scheduled"


@platform_job(name=PUBLISH_JOB, queue=DEFAULT)
def publish_scheduled_job() -> dict[str, int]:
    return publish_due()


__all__ = ["publish_scheduled_job", "revalidate"]
