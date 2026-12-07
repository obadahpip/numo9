"""Alert drill switch (S-04-T13): ``/ops/test-alert``.

``POST /api/v1/platform/ops/test-alert`` (``platform.ops.drill``, platform owner) raises the test
alert for ``minutes`` (1–60, default 15): ``/metrics/business`` then exposes
``numo9_test_alert_active{raised_by="<user public id>"} 1`` and the rule ``NUMO9TestAlert``
(RB-26, severity ``info``) fires through Alertmanager to the drill route — the end-to-end path
every real alert takes (metric → Prometheus rule → Alertmanager → recipients, and the console's
incident list). ``DELETE`` clears it early; it clears itself when the time is up. ``GET`` shows the
state. Raising and clearing are audited (platform events).

The switch lives in the shared cache (Redis in production), so every gunicorn worker serves the
same value to the scrape.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.cache import cache
from django.utils import timezone

from numo9.audit.service import record

CACHE_KEY = "ops:test-alert"
DEFAULT_MINUTES = 15
MAX_MINUTES = 60


def current() -> dict[str, Any] | None:
    state = cache.get(CACHE_KEY)
    if not state:
        return None
    if dt.datetime.fromisoformat(state["expires_at"]) <= timezone.now():
        return None
    return dict(state)


def raise_test_alert(actor: Any, minutes: int = DEFAULT_MINUTES) -> dict[str, Any]:
    if not 1 <= minutes <= MAX_MINUTES:
        raise ValueError(f"minutes must be 1–{MAX_MINUTES}")
    now = timezone.now()
    state = {
        "raised_by": str(getattr(actor, "public_id", "") or "system"),
        "raised_at": now.isoformat(),
        "expires_at": (now + dt.timedelta(minutes=minutes)).isoformat(),
    }
    cache.set(CACHE_KEY, state, timeout=minutes * 60)
    record(
        "platform.ops.test_alert.raised",
        organisation=None,
        object_type="ops.TestAlert",
        object_id="NUMO9TestAlert",
        object_label="NUMO9TestAlert",
        meta={"minutes": minutes, "expires_at": state["expires_at"]},
        actor=actor,
    )
    return state


def clear_test_alert(actor: Any) -> bool:
    was = current() is not None
    cache.delete(CACHE_KEY)
    if was:
        record(
            "platform.ops.test_alert.cleared",
            organisation=None,
            object_type="ops.TestAlert",
            object_id="NUMO9TestAlert",
            object_label="NUMO9TestAlert",
            actor=actor,
        )
    return was
