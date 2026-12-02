"""ABC classification of the ranked items (H-09-T07; definitions: ``docs/analytics/metrics.md``).

Pareto classes by **share of net revenue**, in revenue rank order: an item is **A** while the
cumulative revenue of the items ranked above it is under the A threshold (80 % by default), **B**
while it is under A + B (95 %), otherwise **C** — so the item that crosses a threshold belongs to
the class it starts in. Items with zero or negative revenue are C; with no positive revenue at all
every item is C. The thresholds are the organisation's (``AnalyticsSettings``; 80 / 15 / 5 until
someone changes them, ``set_thresholds`` audits the change).

``classify(rows, a, b)`` → {item id: "A" | "B" | "C"} from ``RankRow``s (any order: it uses their
revenue and cumulative revenue from the ranking query's window function); ``apply(result,
organisation)`` returns the ranking's rows with their class and ``summary`` counts and shares per
class.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from .analytics_models import ABC_A_DEFAULT, ABC_B_DEFAULT, AnalyticsSettings
from .analytics_rankings import RankingResult, RankRow
from .models import InventoryError

HUNDRED = Decimal(100)
CLASSES = ("A", "B", "C")


def settings_for(organisation: Any) -> AnalyticsSettings:
    found = AnalyticsSettings._base_manager.filter(
        organisation_id=organisation.pk, deleted_at__isnull=True
    ).first()
    return found if found is not None else AnalyticsSettings(organisation=organisation)


def thresholds(organisation: Any) -> tuple[Decimal, Decimal]:
    chosen = settings_for(organisation)
    return Decimal(chosen.abc_a), Decimal(chosen.abc_b)


def validate(a: Decimal, b: Decimal) -> None:
    cents = Decimal("0.01")
    if a <= 0 or b < 0 or a + b >= HUNDRED or a != a.quantize(cents) or b != b.quantize(cents):
        raise InventoryError(
            _(
                "Class A must be above 0 %, class B 0 % or more, and A + B below 100 % "
                "(two decimals at most)."
            ),
            code="inventory.analytics.abc_thresholds",
        )


def set_thresholds(
    organisation: Any, a: Decimal, b: Decimal, user: Any = None
) -> AnalyticsSettings:
    """Change the organisation's thresholds (audited through ``AuditedModel``)."""
    from numo9.tenancy.context import org_context

    a, b = Decimal(a), Decimal(b)
    validate(a, b)
    with org_context(organisation):
        chosen = settings_for(organisation)
        chosen.abc_a, chosen.abc_b = a, b
        if chosen._state.adding and getattr(user, "is_authenticated", False):
            chosen.created_by = user
        chosen.save()
        return chosen


def classify(
    rows: Iterable[RankRow], a: Decimal = ABC_A_DEFAULT, b: Decimal = ABC_B_DEFAULT
) -> dict[int, str]:
    rows = list(rows)
    total = sum((r.revenue for r in rows if r.revenue > 0), Decimal(0))
    out: dict[int, str] = {}
    for row in rows:
        if total <= 0 or row.revenue <= 0:
            out[row.item_id] = "C"
            continue
        before = (row.cumulative_revenue - row.revenue) * HUNDRED / total
        out[row.item_id] = "A" if before < a else "B" if before < a + b else "C"
    return out


def apply(result: RankingResult, organisation: Any) -> list[RankRow]:
    """The ranking's rows with their ABC class (the organisation's thresholds)."""
    a, b = thresholds(organisation)
    classes = classify(result.rows, a, b)
    return [replace(row, abc=classes[row.item_id]) for row in result.rows]


def summary(rows: Iterable[RankRow]) -> dict[str, dict[str, Any]]:
    """Items and revenue per class, with the share of the total revenue (one decimal)."""
    rows = list(rows)
    total = sum((r.revenue for r in rows), Decimal(0))
    out: dict[str, dict[str, Any]] = {}
    for letter in CLASSES:
        mine = [r for r in rows if r.abc == letter]
        revenue = sum((r.revenue for r in mine), Decimal("0.00"))
        share = (revenue * HUNDRED / total).quantize(Decimal("0.1")) if total else Decimal("0.0")
        out[letter] = {"items": len(mine), "revenue": revenue, "share": share}
    return out
