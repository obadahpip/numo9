"""The status poller (P-06-T13) — moves submitted payments on without anyone watching.

``poll_due(now=None, limit=500)`` — every ``TrackedPayment`` whose ``next_poll_at`` has come
(initiated, submitted or needs review — final payments have none), oldest first: asks its
provider for the status through the gateway (``service.status``: logged, applied, listeners told),
each payment in its own organisation and its own transaction. A provider error (timeout, outage)
on one payment never stops the others: the payment is simply asked again at its next time
(``next_poll_after``: 5 minutes for the first 24 hours, then hourly) and counted in ``errors``.
Returns ``{"checked", "changed", "errors"}``.

Run every 5 minutes by Celery beat (``numo9.taxproviders.poll``, ``tasks.poll_job``) — the backoff
lives in each payment's ``next_poll_at``, so a payment older than 24 hours is asked once an hour
even though the job runs every 5 minutes; polling stops when the status is final.
"""

from __future__ import annotations

from typing import Any

from django.utils import timezone

from .interface import ProviderError

JOB = "numo9.taxproviders.poll"


def poll_due(now: Any = None, limit: int = 500) -> dict[str, int]:
    from .models import TrackedPayment
    from .service import next_poll_after, status

    moment = now or timezone.now()
    rows = list(
        TrackedPayment._base_manager.filter(
            deleted_at__isnull=True, next_poll_at__isnull=False, next_poll_at__lte=moment
        )
        .select_related("organisation")
        .order_by("next_poll_at", "pk")[:limit]
    )
    counts = {"checked": 0, "changed": 0, "errors": 0}
    for row in rows:
        counts["checked"] += 1
        before = row.status
        try:
            fresh = status(row.organisation, row.provider_key, row.ref, source="poll")
        except ProviderError:
            counts["errors"] += 1
            TrackedPayment._base_manager.filter(pk=row.pk).update(
                next_poll_at=next_poll_after(row.submitted_at, moment, row.status),
                last_polled_at=moment,
                polls=row.polls + 1,
            )
            continue
        if fresh is not None and fresh.status != before:
            counts["changed"] += 1
    return counts
