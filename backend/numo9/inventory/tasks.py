"""Celery tasks of the inventory app (found by Celery's autodiscovery of ``tasks`` modules): the
costing recalculation (H-05-T09), the daily batch expiry alerts (H-06-T09) and the nightly
low-stock alerts (H-07-T03)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .expiry import JOB as EXPIRY_ALERTS
from .expiry import alert_all
from .recalc import recalculate_costs
from .reorder import JOB as LOW_STOCK_ALERTS
from .reorder import nightly as low_stock_nightly


@platform_job(name=EXPIRY_ALERTS, queue=DEFAULT)
def expiry_alerts() -> dict[str, int]:
    """Daily (beat): batches in stock expiring within each organisation's alert days, or expired,
    are reported to the bookkeepers once per expiry date (``expiry.alert_all``)."""
    return alert_all()


@platform_job(name=LOW_STOCK_ALERTS, queue=DEFAULT)
def low_stock_alerts() -> dict[str, int]:
    """Nightly (beat): every reorder rule and open alert re-evaluated, then one digest per
    organisation of the items newly below their reorder point (``reorder.nightly``, H-07-T03)."""
    return low_stock_nightly()


__all__ = ["expiry_alerts", "low_stock_alerts", "recalculate_costs"]
