"""The dashboard tile "Top 5 items by margin" (H-09-T11, K-05 widget ``top_items_by_margin``).

``top_items_by_margin(organisation, today)`` — the margin ranking of this calendar month to date
(the best-sellers service, never separate math: K-05 business rule), its first five rows (rank,
item, margin $, margin %, movement against the month before), the month's total margin of the
ranked items and their count, the freshness stamp and the link to the best-sellers screen. No
sale with a cost yet → no rows, margin 0.00 and 0 items: the tile's one-sentence 0 state.
Registered in the widget library (feature ``inventory.analytics.read``: gated without the
Inventory product) and the widget services from ``InventoryConfig.ready``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from .analytics_rankings import RankingQuery, rankings
from .analytics_refresh import freshness

KEY = "top_items_by_margin"
SHOWN = 5


def top_items_by_margin(organisation: Any, today: dt.date) -> dict[str, Any]:
    start = today.replace(day=1)
    result = rankings(organisation, RankingQuery(start, today, metric="margin"))
    total = sum((row.margin or Decimal(0) for row in result.rows), Decimal("0.00"))
    return {
        "period": {"from": start.isoformat(), "to": today.isoformat()},
        "items": [
            {
                "rank": row.rank,
                "movement": row.movement,
                "item": {"code": row.code, "name": row.name},
                "margin": f"{row.margin:.2f}" if row.margin is not None else None,
                "margin_pct": f"{row.margin_pct:.1f}" if row.margin_pct is not None else None,
            }
            for row in result.top(SHOWN)
        ],
        "count": len(result.rows),
        "total_margin": f"{total:.2f}",
        "freshness": freshness(organisation)["as_of"],
        "href": f"/o/{organisation.public_id}/inventory/analytics/best-sellers?metric=margin",
    }


def register() -> None:
    """The widget in the K-05 library and its data service."""
    from numo9.dashboard.data import register_service
    from numo9.dashboard.widgets import LIBRARY, WidgetType

    LIBRARY[KEY] = WidgetType(
        KEY,
        _("Top 5 items by margin"),
        _("The items that made the most gross margin this month."),
        "inventory.analytics.read",
    )
    register_service(KEY, lambda org, user, settings, today: top_items_by_margin(org, today))
