"""Guard rails of price scenarios (H-12-T07; EXTRA X5): warnings per line, never blocking.

``check_line(line, projection, min_margin_pct, item)`` → a list of ``{"code", "severity",
"params"}`` (``describe`` turns one into words in the reader's language):

- ``below_landed_cost`` (warning) — the projected price is below the item's landed unit cost
  (``price_scenarios.landed_unit_costs``; compared only for a scenario in the base currency);
- ``below_min_margin`` (warning) — the projected contribution margin % (CM ÷ revenue) is below the
  organisation's minimum (``AnalyticsSettings.min_margin_pct``, 0 % = below break-even by default);
- ``units_floored`` (warning) — the elasticity took the units below 0: shown as 0;
- ``archived_item`` (warning) — the item is archived: a price can still be applied;
- ``no_baseline`` (warning) — no sales in the baseline period and no expected units: the
  projection has 0 units;
- ``no_price`` / ``no_cost`` (warning) — no current price for a relative change / no landed cost
  for a target margin: nothing is projected for the line;
- ``manual_units`` (info) — the projection uses the expected units typed for the line.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils.translation import gettext as _

from .analytics_models import MIN_MARGIN_DEFAULT, AnalyticsSettings

WARNING = "warning"
INFO = "info"
ORDER = (
    "no_price", "no_cost", "below_landed_cost", "below_min_margin", "units_floored",
    "no_baseline", "archived_item", "manual_units",
)  # fmt: skip


def min_margin(organisation: Any) -> Decimal:
    found = (
        AnalyticsSettings._base_manager.filter(
            organisation_id=organisation.pk, deleted_at__isnull=True
        )
        .values_list("min_margin_pct", flat=True)
        .first()
    )
    return Decimal(found) if found is not None else MIN_MARGIN_DEFAULT


def _fmt(value: Decimal | None, places: str = "0.01") -> str:
    if value is None:
        return ""
    return f"{Decimal(value).quantize(Decimal(places), rounding=ROUND_HALF_UP)}"


def check_line(
    line: Any, projection: Any, min_margin_pct: Decimal, *, item: Any
) -> list[dict[str, Any]]:
    """The guard-rail warnings of one projected line (module docstring)."""
    from numo9.orgsettings.models import BASE_CURRENCY

    found: dict[str, dict[str, Any]] = {}

    def add(code: str, severity: str = WARNING, **params: str) -> None:
        found[code] = {"code": code, "severity": severity, "params": params}

    flags = set(projection.flags)
    for flag in ("no_price", "no_cost", "units_floored", "no_baseline"):
        if flag in flags:
            add(flag)
    if "manual_units" in flags:
        add("manual_units", INFO, units=_fmt(line.expected_units, "0.0001").rstrip("0").rstrip("."))
    price = projection.price
    cost = line.unit_cost
    in_base = getattr(line.scenario, "currency", BASE_CURRENCY) == BASE_CURRENCY
    if price is not None and cost is not None and in_base and price < cost:
        add("below_landed_cost", price=_fmt(price), cost=_fmt(cost))
    if price is not None and projection.revenue > 0:
        margin = projection.cm / projection.revenue * 100
        if margin < min_margin_pct:
            add("below_min_margin", margin=_fmt(margin, "0.1"), minimum=_fmt(min_margin_pct, "0.1"))
    if getattr(item, "status", "active") == "archived":
        add("archived_item")
    return [found[code] for code in ORDER if code in found]


def describe(warning: dict[str, Any]) -> str:
    """One warning in words (the reader's language)."""
    params = warning.get("params") or {}
    texts = {
        "below_landed_cost": _("Below landed cost: %(price)s is under the unit cost %(cost)s."),
        "below_min_margin": _(
            "Below the minimum margin: %(margin)s %% contribution margin, minimum %(minimum)s %%."
        ),
        "units_floored": _("The elasticity takes units below 0: shown as 0."),
        "archived_item": _("This item is archived."),
        "no_baseline": _(
            "No sales in the baseline period: enter expected units to project this item."
        ),
        "no_price": _("No current price for this item: set a target price."),
        "no_cost": _("No landed cost for this item: a target margin can't be worked out."),
        "manual_units": _("Projected from %(units)s expected units (no baseline sales)."),
    }
    text = texts.get(str(warning.get("code")))
    if text is None:
        return str(warning.get("code", ""))
    try:
        return str(text) % params
    except (KeyError, ValueError, TypeError):
        return str(text)
