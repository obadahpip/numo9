"""Freshness of the inventory analytics (H-09-T05): the nightly full rebuild and the on-demand
refresh of the ``SalesItemFact`` snapshot.

- ``nightly()`` — the platform job ``numo9.inventory.rebuild_sales_facts`` (``tasks.py``, Celery
  beat every night): every organisation with sales lines of items (or facts left from earlier) is
  rebuilt in full (``analytics_facts.rebuild``: one transaction under the organisation's advisory
  lock, so the job is **idempotent** — running it twice, or a worker restart, leaves the same
  rows) and gets a new freshness stamp; a failing organisation is logged and skipped.
- ``refresh(organisation, user)`` — the Refresh button (``POST …/inventory/analytics/refresh``):
  an organisation with up to ``INLINE_LINES`` sales lines is rebuilt at once (the answer carries
  the new stamp); a bigger one is rebuilt by the organisation job
  ``numo9.inventory.refresh_sales_facts`` (one run per organisation and minute: pressing twice
  starts one job), the answer names the job and keeps the current stamp until it finishes.
- ``freshness(organisation)`` — ``{as_of, updated_at, rows, duration_ms}``: ``as_of`` is the
  last full build (None before the first), ``updated_at`` the last incremental update.
"""

from __future__ import annotations

import logging
from typing import Any

from django.utils import timezone

from numo9.jobs.queues import REPORTS
from numo9.jobs.runtime import org_job, start_job

from .analytics_facts import RebuildResult, rebuild
from .analytics_models import SalesFactState, SalesItemFact

logger = logging.getLogger(__name__)
JOB = "numo9.inventory.refresh_sales_facts"
NIGHTLY = "numo9.inventory.rebuild_sales_facts"
#: Above this many sales lines with an item, Refresh runs in the background.
INLINE_LINES = 20_000


def freshness(organisation: Any) -> dict[str, Any]:
    state = SalesFactState._base_manager.filter(organisation_id=organisation.pk).first()
    if state is None:
        return {"as_of": None, "updated_at": None, "rows": 0, "duration_ms": 0}
    return {
        "as_of": state.built_at.isoformat(),
        "updated_at": state.updated_at.isoformat(),
        "rows": state.rows,
        "duration_ms": state.duration_ms,
    }


def sales_line_count(organisation: Any) -> int:
    from numo9.sales.models import CreditNoteLine, InvoiceLine

    return sum(
        model._base_manager.filter(organisation_id=organisation.pk, item_id__isnull=False).count()
        for model in (InvoiceLine, CreditNoteLine)
    )


def refresh(organisation: Any, user: Any = None) -> dict[str, Any]:
    """Rebuild now (small organisations) or start the job (module docstring)."""
    if sales_line_count(organisation) <= INLINE_LINES:
        done: RebuildResult = rebuild(organisation)
        return {"status": "done", "job": None, "rows": done.rows, **freshness(organisation)}
    minute = timezone.now().strftime("%Y%m%dT%H%M")
    run = start_job(
        refresh_sales_facts,
        organisation=organisation,
        key=f"refresh:{minute}",
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    return {"status": "queued", "job": str(run.public_id), **freshness(organisation)}


@org_job(name=JOB, queue=REPORTS, max_retries=3)
def refresh_sales_facts(*, org_id: str) -> dict[str, Any]:
    """The on-demand rebuild of one organisation's facts (idempotent)."""
    from numo9.tenancy.models import Organisation

    done = rebuild(Organisation._base_manager.get(public_id=org_id))
    return {"rows": done.rows, "duration_ms": done.duration_ms}


def organisations_to_rebuild() -> list[Any]:
    """Organisations with sales lines of items, or with facts to clear."""
    from numo9.sales.models import CreditNoteLine, InvoiceLine
    from numo9.tenancy.models import Organisation

    ids: set[int] = set()
    for model in (InvoiceLine, CreditNoteLine, SalesItemFact):
        rows = model._base_manager.all()
        if model is not SalesItemFact:
            rows = rows.filter(item_id__isnull=False)
        ids |= set(rows.values_list("organisation_id", flat=True).distinct().order_by())
    return list(Organisation.objects.filter(pk__in=ids).order_by("pk"))


def nightly() -> dict[str, int]:
    """Rebuild every organisation's facts (module docstring)."""
    totals = {"organisations": 0, "rows": 0, "failed": 0}
    for organisation in organisations_to_rebuild():
        try:
            done = rebuild(organisation)
        except Exception:  # one organisation's failure never stops the others' rebuild
            logger.exception("sales facts rebuild failed", extra={"org_id": organisation.pk})
            totals["failed"] += 1
            continue
        totals["organisations"] += 1
        totals["rows"] += done.rows
    return totals
