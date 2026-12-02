"""The monthly depreciation auto-run (I-02-T09, A-08): organisations that ask for it get the
month's run posted by itself.

``AssetSettings.auto_run_depreciation`` is **off by default** (``asset_settings`` creates the row
with its defaults on first read). For each organisation that turned it on, the hourly beat job
``numo9.assets.depreciation_auto_runs`` (``dispatch``) works out the period due — the last month end
before the organisation's own date (A-05 ``local_date``: organisations' days start at different UTC
hours) — and, when no posted run covers it yet, starts the organisation job
``numo9.assets.depreciation_auto_run`` with ``start_job(key=<period end>)``. The job's idempotency
key is therefore ``<task>:<organisation>:<period end>`` — **organisation + period**: the same
period is started once whatever the number of beats, ticks or dispatches.

The job (``auto_run``) posts through ``runs.post_run`` (source *scheduler*, ``if_posted="return"``):
inside the organisation's advisory lock it finds a run already posted for the period (a person
posted it first) and returns it, so a redelivered message, a worker restarted half-way (the job is
atomic: the run, its journal and the job's success commit together or not at all) or a person and
the job at once still give **one run per period**. A period the run can't post (a lock date,
nothing to depreciate) is recorded in the job's result with the refusal's code and message and is
not retried automatically — its key is used; the accountant posts it from the wizard. A period
rolled back by a person isn't posted again by the job either (same key).
"""

from __future__ import annotations

import datetime as dt
import logging
from collections import Counter
from typing import Any

from django.utils import timezone

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .run_models import AssetSettings, DepreciationRun, RunSource, RunStatus

logger = logging.getLogger(__name__)
DISPATCH_JOB = "numo9.assets.depreciation_auto_runs"
RUN_JOB = "numo9.assets.depreciation_auto_run"


def asset_settings(organisation: Organisation) -> AssetSettings:
    """The organisation's fixed-asset settings, created with the defaults on first read."""
    with org_context(organisation):
        found: AssetSettings | None = AssetSettings.objects.filter(deleted_at__isnull=True).first()
        if found is None:
            found = AssetSettings(organisation=organisation)
            found.save()
        return found


def due_period(organisation: Organisation, now: dt.datetime | None = None) -> dt.date:
    """The period end the auto-run posts: the last month end before the organisation's date."""
    from numo9.orgsettings.locks import local_date

    from .runs import last_month_end

    return last_month_end(local_date(organisation, now or timezone.now()))


def covered(organisation: Organisation, period_end: dt.date) -> bool:
    """A posted run already reaches ``period_end``."""
    with org_context(organisation):
        return bool(
            DepreciationRun.objects.filter(
                status=RunStatus.POSTED, period_end__gte=period_end
            ).exists()
        )


def auto_run(organisation: Organisation, period_end: dt.date) -> dict[str, Any]:
    """Post the period's run once (module docstring); refusals are returned, not raised."""
    from .runs import DepreciationRefused, journal_label, post_run

    try:
        result = post_run(
            organisation,
            period_end,
            source=RunSource.SCHEDULER,
            if_posted="return",
        )
    except DepreciationRefused as refused:
        logger.info(
            "depreciation auto-run of %s to %s refused: %s",
            organisation.public_id,
            period_end,
            refused.code,
        )
        return {
            "status": "refused",
            "period_end": period_end.isoformat(),
            "code": str(refused.code),
            "message": str(refused.messages[0]),
        }
    return {
        "status": "posted" if result.created else "already_posted",
        "period_end": period_end.isoformat(),
        "run": str(result.run.public_id),
        "journal": journal_label(result.run.journal),
        "total": f"{result.run.total:.2f}",
    }


def dispatch(now: dt.datetime | None = None) -> dict[str, int]:
    """Start the due auto-run of every organisation that asked for it (module docstring)."""
    from numo9.jobs.runtime import start_job

    from .tasks import depreciation_auto_run_job

    now = now or timezone.now()
    counts: Counter[str] = Counter(started=0, duplicate=0, covered=0)
    organisations = Organisation.objects.filter(
        pk__in=AssetSettings._base_manager.filter(
            auto_run_depreciation=True, deleted_at__isnull=True
        ).values("organisation_id")
    ).order_by("pk")
    for organisation in organisations:
        period_end = due_period(organisation, now)
        if covered(organisation, period_end):
            counts["covered"] += 1
            continue
        run = start_job(
            depreciation_auto_run_job,
            organisation=organisation,
            key=period_end.isoformat(),
            period_end=period_end.isoformat(),
        )
        counts["started" if getattr(run, "started_now", False) else "duplicate"] += 1
    return dict(counts)


__all__ = ["DISPATCH_JOB", "RUN_JOB", "asset_settings", "auto_run", "dispatch", "due_period"]
