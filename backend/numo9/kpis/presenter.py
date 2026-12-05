"""Request parameters and response bodies of the KPI APIs (H-13-T08), shared with the exports, the
K-05 widget and the K-06 management-pack hook.

``parse_period(params, organisation)`` → ``(period, compare, preset, compare_mode)``: ``preset``
(``this_month``, ``last_month``, ``this_quarter`` — the default —, ``last_quarter``, ``ytd`` (fiscal
year to date), ``last_90_days``, ``last_12_months``; the H-09 presets) or ``from`` + ``to`` (to at
most today, at most ``MAX_DAYS`` long), and ``compare`` = ``previous`` (the default: the previous
period of the same length — whole months shift by months), ``prior_year`` or ``none``. Refusals
are ``KpiParameterError(field, message)`` (400 ``kpis.parameter``).

``grid_body(organisation, group, …)`` → the screen's body: the group (code, label, sections), the
period and compare period, ``computed_at``, ``can_manage`` and one entry per KPI — key, name and
description (translated), section, unit, decimals, direction, value, compare, change, status and
its words, threshold, n/a reason / message / action, the formula (key, version, scope, default
flag, expression, source note) with ``default_formula``, the inputs (symbol, data source, label,
unit, value and link) and the trend.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.utils.translation import gettext as _

from .evaluation import Period, evaluate
from .registry import GROUPS, KpiGroup, get_group

PRESETS = (
    "this_month",
    "last_month",
    "this_quarter",
    "last_quarter",
    "ytd",
    "last_90_days",
    "last_12_months",
)
DEFAULT_PRESET = "this_quarter"
COMPARES = ("previous", "prior_year", "none")
DEFAULT_COMPARE = "previous"
MAX_DAYS = 3 * 366
DEFAULT_TREND = 6


class KpiParameterError(ValueError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


def today(organisation: Any) -> dt.date:
    from numo9.contacts.models import organisation_today

    return organisation_today(organisation)


def _date(params: Any, name: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(params.get(name)))
    except ValueError:
        raise KpiParameterError(name, _("Enter a date as YYYY-MM-DD.")) from None


def parse_group(params: Any) -> KpiGroup:
    code = params.get("group") or "inventory"
    if code not in GROUPS:
        raise KpiParameterError(
            "group", _("Choose one of: %(groups)s.") % {"groups": ", ".join(sorted(GROUPS))}
        )
    return get_group(code)


def parse_period(params: Any, organisation: Any) -> tuple[Period, Period | None, str, str]:
    from numo9.inventory.analytics_api import preset_period
    from numo9.reports.parameters import DateRange, comparison_ranges

    now = today(organisation)
    if params.get("from") or params.get("to"):
        start, end, preset = _date(params, "from"), _date(params, "to"), "custom"
        if end < start:
            raise KpiParameterError("to", _("The period ends before it starts."))
        if end > now:
            raise KpiParameterError("to", _("Choose today or an earlier date."))
        if (end - start).days + 1 > MAX_DAYS:
            raise KpiParameterError("from", _("Choose a period of at most three years."))
    else:
        preset = params.get("preset") or DEFAULT_PRESET
        if preset not in PRESETS:
            raise KpiParameterError(
                "preset", _("Choose one of: %(presets)s.") % {"presets": ", ".join(PRESETS)}
            )
        start, end = preset_period(organisation, preset, now)
    mode = params.get("compare") or DEFAULT_COMPARE
    if mode not in COMPARES:
        raise KpiParameterError(
            "compare", _("Choose one of: %(modes)s.") % {"modes": ", ".join(COMPARES)}
        )
    compare = None
    if mode != "none":
        reports_mode = "previous" if mode == "previous" else "prior_year"
        [found] = comparison_ranges(DateRange(start, end), reports_mode, 1)
        compare = Period(found.start, found.end)
    return Period(start, end), compare, preset, mode


def parse_trend(params: Any, default: int = DEFAULT_TREND) -> int:
    try:
        value = int(params.get("trend") if params.get("trend") not in (None, "") else default)
    except (TypeError, ValueError):
        value = -1
    if not 0 <= value <= 12:
        raise KpiParameterError("trend", _("Enter a number from 0 to 12."))
    return value


def status_label(status: str | None) -> str:
    return {
        "on_target": _("On target"),
        "watch": _("Watch"),
        "alert": _("Alert"),
    }.get(status or "", "")


def unit_suffix(unit: str) -> str:
    return {"percent": " %", "ratio": " ×", "days": " " + _("days")}.get(unit, "")


def display(value: str | None, unit: str) -> str:
    """A value with its unit for exports (n/a when there is none)."""
    if value is None:
        return _("n/a")
    if unit == "currency":
        return f"${value}"
    return f"{value}{unit_suffix(unit)}"


def _kpi_body(row: dict[str, Any]) -> dict[str, Any]:
    definition = row.pop("definition")
    formula = row.get("formula")
    return {
        "key": row["key"],
        "name": _(definition.name),
        "description": _(definition.description) if definition.description else "",
        "section": definition.section,
        "unit": definition.unit,
        "decimals": definition.decimals,
        "direction": definition.direction,
        "value": row["value"],
        "reason": row["reason"],
        "message": row["message"],
        "action": row["action"],
        "compare": row["compare"],
        "change": row["change"],
        "status": row["status"],
        "status_label": status_label(row["status"]),
        "threshold": row["threshold"],
        "formula": formula,
        "default_formula": bool(formula and formula.get("is_default")),
        "inputs": row["inputs"],
        "trend": row["trend"],
    }


def group_body(group: KpiGroup) -> dict[str, Any]:
    return {
        "code": group.code,
        "label": str(group.label),
        "sections": [{"code": code, "label": str(label)} for code, label in group.sections],
    }


def grid_body(
    organisation: Any,
    group: KpiGroup,
    period: Period,
    compare: Period | None,
    *,
    preset: str = "custom",
    compare_mode: str = "none",
    trend: int = 0,
    keys: list[str] | None = None,
    can_manage: bool = False,
) -> dict[str, Any]:
    grid = evaluate(organisation, group.code, period, compare, trend=trend, keys=keys)
    return {
        "group": group_body(group),
        "groups": [group_body(g) for g in GROUPS.values()],
        "period": {**grid["period"], "preset": preset},
        "compare": None if grid["compare"] is None else {**grid["compare"], "mode": compare_mode},
        "computed_at": grid["computed_at"],
        "can_manage": can_manage,
        "kpis": [_kpi_body(dict(row)) for row in grid["kpis"]],
    }
