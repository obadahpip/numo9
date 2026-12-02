"""Celery tasks of the inventory app (found by Celery's autodiscovery of ``tasks`` modules): the
costing recalculation (H-05-T09), the daily batch expiry alerts (H-06-T09), the nightly
low-stock alerts (H-07-T03) and the nightly rebuild of the analytics facts with its on-demand
refresh (H-09-T05)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .analytics_refresh import NIGHTLY as REBUILD_SALES_FACTS
from .analytics_refresh import nightly as rebuild_all_sales_facts
from .analytics_refresh import refresh_sales_facts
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


@platform_job(name=REBUILD_SALES_FACTS, queue=DEFAULT)
def rebuild_sales_facts() -> dict[str, int]:
    """Nightly (beat): every organisation's analytics facts rebuilt in full, idempotent
    (``analytics_refresh.nightly``, H-09-T05)."""
    return rebuild_all_sales_facts()


__all__ = [
    "expiry_alerts",
    "low_stock_alerts",
    "rebuild_sales_facts",
    "recalculate_costs",
    "refresh_sales_facts",
]
