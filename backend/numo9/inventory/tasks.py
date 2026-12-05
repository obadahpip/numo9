"""Celery tasks of the inventory app (found by Celery's autodiscovery of ``tasks`` modules): the
costing recalculation (H-05-T09), the daily batch expiry alerts (H-06-T09), the nightly
low-stock alerts (H-07-T03), the nightly rebuild of the analytics facts with its on-demand
refresh (H-09-T05), the nightly daily stock snapshots (H-10-T02) and the weekly reorder digest
(H-11-T16)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .analytics_refresh import NIGHTLY as REBUILD_SALES_FACTS
from .analytics_refresh import nightly as rebuild_all_sales_facts
from .analytics_refresh import refresh_sales_facts
from .eoq_digest import JOB as REORDER_DIGEST
from .eoq_digest import weekly as reorder_digest_weekly
from .expiry import JOB as EXPIRY_ALERTS
from .expiry import alert_all
from .recalc import recalculate_costs
from .reorder import JOB as LOW_STOCK_ALERTS
from .reorder import nightly as low_stock_nightly
from .snapshots import JOB as STOCK_SNAPSHOTS
from .snapshots import nightly as snapshots_nightly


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


@platform_job(name=REORDER_DIGEST, queue=DEFAULT)
def reorder_digest() -> dict[str, int]:
    """Weekly (beat, Mondays): one reorder digest per organisation with items still to order,
    once per ISO week (``eoq_digest.weekly``, H-11-T16)."""
    return reorder_digest_weekly()


@platform_job(name=REBUILD_SALES_FACTS, queue=DEFAULT)
def rebuild_sales_facts() -> dict[str, int]:
    """Nightly (beat): every organisation's analytics facts rebuilt in full, idempotent
    (``analytics_refresh.nightly``, H-09-T05)."""
    return rebuild_all_sales_facts()


@platform_job(name=STOCK_SNAPSHOTS, queue=DEFAULT)
def stock_snapshots() -> dict[str, object]:
    """Nightly (beat): every organisation's daily stock snapshots built through its yesterday,
    the last days rebuilt, old daily rows compacted, partitions kept ready
    (``snapshots.nightly``, H-10-T02)."""
    return snapshots_nightly()


__all__ = [
    "expiry_alerts",
    "low_stock_alerts",
    "rebuild_sales_facts",
    "recalculate_costs",
    "refresh_sales_facts",
    "reorder_digest",
    "stock_snapshots",
]
