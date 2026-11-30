"""Background jobs of the currencies app (R-01-T03).

``fetch_rates`` — nightly (beat, after the Bank of Canada publishes at ~16:30 ET): the provider's
rates for the last ``LOOKBACK_DAYS`` days up to today in Toronto are fetched and stored
(``providers.fetch_and_store``). Re-reading a few days back fills a day a failed night missed and
picks up a rate the Bank revised; storing is idempotent.

**Retry and alert.** A feed error (``RateFeedError``, network, HTTP) is retried by the job
runtime with exponential backoff (A-08-T04, ``max_retries`` 5 over ~2 hours). Only the **last**
try alerts — one ``currencies.fx_feed.failed`` error event (structured log → Sentry, the
monitoring channel until S-04 adds its alert rules), never one per retry. Documents are still
allowed while the feed is down: the resolver falls back to the prior business day (labelled) and
users can enter a manual rate (R-01-T05).
"""

from __future__ import annotations

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from django.utils import timezone

from numo9.jobs.queues import IO
from numo9.jobs.runtime import current_job, platform_job

from .models import BANK_OF_CANADA
from .providers import fetch_and_store, get_provider

FETCH_RATES = "numo9.currencies.fetch_rates"
#: Days re-read on every run (a missed night or a revised rate is picked up).
LOOKBACK_DAYS = 7
PUBLISHER_TZ = ZoneInfo("America/Toronto")

log = structlog.get_logger("numo9.currencies")


def today_in_toronto(now: dt.datetime | None = None) -> dt.date:
    return (now or timezone.now()).astimezone(PUBLISHER_TZ).date()


def is_last_try() -> bool:
    """True when the running job has no retry left (or runs outside the job runtime)."""
    run = current_job()
    return run is None or run.attempts > run.max_retries


@platform_job(name=FETCH_RATES, queue=IO, atomic=False, max_retries=5, backoff_base=300.0)
def fetch_rates(*, provider: str = BANK_OF_CANADA, days: int = LOOKBACK_DAYS) -> dict[str, Any]:
    """Fetch and store the provider's rates for the last ``days`` days (module docstring)."""
    end = today_in_toronto()
    start = end - dt.timedelta(days=max(days, 1) - 1)
    source = get_provider(provider)
    try:
        stored = fetch_and_store(source, start, end)
    except Exception as exc:
        if is_last_try():
            log.error(
                "currencies.fx_feed.failed",
                provider=provider,
                start=start.isoformat(),
                end=end.isoformat(),
                error=type(exc).__name__,
                detail=str(exc)[:500],
            )
        raise
    return {"provider": provider, "start": start.isoformat(), "end": end.isoformat()} | (
        stored.as_dict()
    )
