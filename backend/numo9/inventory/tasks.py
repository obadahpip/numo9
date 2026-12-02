"""Celery tasks of the inventory app (found by Celery's autodiscovery of ``tasks`` modules): the
costing recalculation (H-05-T09) and the daily batch expiry alerts (H-06-T09)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .expiry import JOB as EXPIRY_ALERTS
from .expiry import alert_all
from .recalc import recalculate_costs


@platform_job(name=EXPIRY_ALERTS, queue=DEFAULT)
def expiry_alerts() -> dict[str, int]:
    """Daily (beat): batches in stock expiring within each organisation's alert days, or expired,
    are reported to the bookkeepers once per expiry date (``expiry.alert_all``)."""
    return alert_all()


__all__ = ["expiry_alerts", "recalculate_costs"]
