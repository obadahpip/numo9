"""Background jobs of the companion-app registry (discovered by Celery)."""

from __future__ import annotations

from typing import Any

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

ADDON_BILLING_JOB = "numo9.companion_apps.addon_billing"


@platform_job(name=ADDON_BILLING_JOB, queue=DEFAULT)
def addon_billing_job() -> dict[str, Any]:
    """T11: apply add-on starts / ends from the outbox (``billing.process_addon_events``)."""
    from .billing import process_addon_events

    return process_addon_events()


RETIREMENT_JOB = "numo9.companion_apps.enforce_retirement"


@platform_job(name=RETIREMENT_JOB, queue=DEFAULT)
def retirement_job() -> dict[str, Any]:
    """T13: suspend installations still on a retired version past its deadline."""
    from .upgrades import enforce_retirement

    return {"suspended": enforce_retirement()}
