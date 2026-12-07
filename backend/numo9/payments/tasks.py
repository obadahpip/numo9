"""Celery tasks of online payments (discovered by ``app.autodiscover_tasks()``)."""

from __future__ import annotations

from typing import Any

from celery import shared_task

from numo9.jobs.queues import HIGH
from numo9.jobs.retry import backoff_delay

from .processing import EventFailed, process_event

TASK_NAME = "numo9.payments.process_connect_event"
MAX_RETRIES = 8


@shared_task(bind=True, name=TASK_NAME, queue=HIGH, max_retries=MAX_RETRIES, acks_late=True)  # type: ignore[untyped-decorator]
def process_connect_event(self: Any, event_pk: int) -> str:
    """Process one stored Connect event; retried with backoff while its handler fails."""
    try:
        return process_event(event_pk)
    except EventFailed as error:
        raise self.retry(countdown=backoff_delay(self.request.retries + 1), exc=error) from error


@shared_task(name="numo9.payments.ping_gateways")  # type: ignore[untyped-decorator]
def ping_gateways_task() -> dict[str, int]:
    """Background check of every connected account (P-01-T12): status + reachability."""
    from .health import ping_gateways

    return ping_gateways()
