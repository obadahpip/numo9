"""Movement classes Fast / Normal / Slow / Dead (H-10-T05; ``docs/analytics/metrics.md``).

With the organisation's thresholds (``AnalyticsSettings``; defaults dead 180 days, slow 180 days of
cover, fast 30 days of cover), one item × location of the movement analysis is:

- **Dead** — stock on hand and **no sale for ``dead_days`` days**: the days since its last sale
  (or, never sold, since its history started) reach the threshold. Independent of the window;
- **Slow** — stock on hand and **cover above ``slow_cover_days``**, or no recent sales in the
  window (cover ∞) — while not yet dead;
- **Fast** — selling (net quantity sold > 0) with **cover at most ``fast_cover_days``** (an item
  sold out or on back-order while selling is Fast: cover 0);
- **Normal** — everything else (including a pair with no stock and no sales in the window).

``classify(row, thresholds, as_at)`` gives the class and its reason (``dead.idle``,
``slow.no_sales``, ``slow.cover``, ``fast.cover``, ``normal``) — the "Why this class?" text;
``apply(rows, organisation, as_at)`` sets them on the analysis rows. ``thresholds`` /
``set_thresholds`` read and change the organisation's settings (validated, audited through
``AuditedModel``, the row shared with the H-09 ABC thresholds).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from .analytics_abc import settings_for
from .analytics_models import (
    DEAD_DAYS_DEFAULT,
    FAST_COVER_DEFAULT,
    MOVEMENT_WINDOWS,
    SLOW_COVER_DEFAULT,
    THRESHOLD_MAX_DAYS,
    WINDOW_DEFAULT,
)
from .analytics_movement import MovementRow
from .models import InventoryError

FAST, NORMAL, SLOW, DEAD = "fast", "normal", "slow", "dead"
CLASSES = (FAST, NORMAL, SLOW, DEAD)


@dataclass(frozen=True)
class Thresholds:
    dead_days: int = DEAD_DAYS_DEFAULT
    slow_cover_days: int = SLOW_COVER_DEFAULT
    fast_cover_days: int = FAST_COVER_DEFAULT
    window: int = WINDOW_DEFAULT
    exclude_stockouts: bool = False


def thresholds(organisation: Any) -> Thresholds:
    chosen = settings_for(organisation)
    return Thresholds(
        dead_days=int(chosen.dead_days),
        slow_cover_days=int(chosen.slow_cover_days),
        fast_cover_days=int(chosen.fast_cover_days),
        window=int(chosen.window),
        exclude_stockouts=bool(chosen.exclude_stockouts),
    )


def validate(values: Thresholds) -> None:
    for name in ("dead_days", "slow_cover_days", "fast_cover_days"):
        value = getattr(values, name)
        if not 1 <= value <= THRESHOLD_MAX_DAYS:
            raise InventoryError.on(
                name,
                _("Enter a number of days from 1 to %(max)s.") % {"max": THRESHOLD_MAX_DAYS},
                "inventory.analytics.movement_thresholds",
            )
    if values.fast_cover_days >= values.slow_cover_days:
        raise InventoryError.on(
            "fast_cover_days",
            _("Fast (%(fast)s days) must be below Slow (%(slow)s days).")
            % {"fast": values.fast_cover_days, "slow": values.slow_cover_days},
            "inventory.analytics.movement_thresholds",
        )
    if values.window not in MOVEMENT_WINDOWS:
        raise InventoryError.on(
            "window",
            _("Choose 30, 90, 180 or 365 days."),
            "inventory.analytics.movement_thresholds",
        )


def set_thresholds(organisation: Any, values: Thresholds, user: Any = None) -> Thresholds:
    """Change the organisation's movement thresholds and defaults (audited)."""
    from numo9.tenancy.context import org_context

    validate(values)
    with org_context(organisation):
        chosen = settings_for(organisation)
        chosen.dead_days = values.dead_days
        chosen.slow_cover_days = values.slow_cover_days
        chosen.fast_cover_days = values.fast_cover_days
        chosen.window = values.window
        chosen.exclude_stockouts = values.exclude_stockouts
        if chosen._state.adding and getattr(user, "is_authenticated", False):
            chosen.created_by = user
        chosen.save()
    return thresholds(organisation)


def idle_days(row: MovementRow, as_at: dt.date) -> int | None:
    """Days since the last sale (or since the history started, never sold)."""
    since = row.last_sale or row.velocity.first_date
    return (as_at - since).days if since is not None else None


def classify(row: MovementRow, limits: Thresholds, as_at: dt.date) -> tuple[str, str]:
    """(class, reason) of one row (module docstring)."""
    cover = row.cover_days
    if row.on_hand > 0:
        idle = idle_days(row, as_at)
        if idle is not None and idle >= limits.dead_days:
            return DEAD, "dead.idle"
        if cover is None:
            return SLOW, "slow.no_sales"
        if cover > Decimal(limits.slow_cover_days):
            return SLOW, "slow.cover"
    if row.sold > 0 and cover is not None and cover <= Decimal(limits.fast_cover_days):
        return FAST, "fast.cover"
    return NORMAL, "normal"


def apply(
    rows: Iterable[MovementRow], organisation: Any, as_at: dt.date, limits: Thresholds | None = None
) -> list[MovementRow]:
    """The rows with their class (``row.cls``) and reason (``row.reason``)."""
    limits = limits or thresholds(organisation)
    out = []
    for row in rows:
        row.cls, row.reason = classify(row, limits, as_at)
        out.append(row)
    return out


def counts(rows: Iterable[MovementRow]) -> dict[str, int]:
    found = dict.fromkeys(CLASSES, 0)
    for row in rows:
        if row.cls in found:
            found[row.cls] += 1
    return found
