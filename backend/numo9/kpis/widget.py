"""The dashboard widget "Management KPIs" (H-13-T10, K-05 widget ``management_kpis``, wireframe
H-13.4 markers 4–6).

Settings: ``group`` (a declared KPI group, default ``inventory``), ``period`` (``mtd`` month to
date — the default — or ``ytd`` financial year to date) and ``kpis`` (up to four KPI keys of the
group; default: gross margin, inventory turnover, stock-out rate and DIO, or the group's first
four).

``management_kpis(organisation, user, settings, today)`` → the period, the compare period (the
previous period of the same length), the KPIs — key, name, unit, decimals, value, change, status
and its words, threshold, n/a message, default-formula flag — from the evaluation service (never
separate math: K-05 rule), ``can_manage`` and the link to the dashboard with the same period. A
group outside the package answers ``{"gated": true, …}`` with the product (the library entry is
gated by the Inventory key, so the dashboard API answers its 402 gate for the default group).
Registered in the K-05 library and the widget services from ``KpisConfig.ready``.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.utils.translation import gettext_lazy as _

KEY = "management_kpis"
MAX_KPIS = 4
DEFAULT_KPIS = (
    "kpi.inventory.gross_margin_pct",
    "kpi.inventory.inventory_turnover",
    "kpi.inventory.stockout_rate_pct",
    "kpi.inventory.dio",
)


def _group(value: Any) -> str:
    from .registry import GROUPS

    if value not in GROUPS:
        raise ValueError(value)
    return str(value)


def _period(value: Any) -> str:
    if value not in ("mtd", "ytd"):
        raise ValueError(value)
    return str(value)


def _kpis(value: Any) -> list[str]:
    from .models import KpiDefinition

    if not isinstance(value, list) or not 1 <= len(value) <= MAX_KPIS:
        raise ValueError(value)
    keys = list(dict.fromkeys(str(v) for v in value))
    known = set(
        KpiDefinition.objects.filter(key__in=keys, active=True).values_list("key", flat=True)
    )
    if known != set(keys):
        raise ValueError(value)
    return keys


def chosen_keys(group: str, given: list[str] | None) -> list[str]:
    from .evaluation import definitions

    keys = [d.key for d in definitions(group)]
    if given:
        return [k for k in given if k in keys][:MAX_KPIS]
    preferred = [k for k in DEFAULT_KPIS if k in keys]
    return preferred or keys[:MAX_KPIS]


def management_kpis(
    organisation: Any, user: Any, settings: dict[str, Any], today: dt.date
) -> dict[str, Any]:
    from numo9.catalogue.drf import product_of
    from numo9.catalogue.entitlements import get_resolver
    from numo9.catalogue.texts import product_name
    from numo9.inventory.costing_settings import fiscal_year_start
    from numo9.rbac.resolver import has_perm

    from .evaluation import Period
    from .permissions import KPIS_MANAGE, KPIS_VIEW
    from .presenter import grid_body
    from .registry import get_group

    group = get_group(settings.get("group") or "inventory")
    period_kind = settings.get("period") or "mtd"
    org = organisation.public_id
    if not get_resolver().allows(organisation, group.feature):
        product = product_of(group.feature)
        return {"gated": True, "group": group.code, "feature": group.feature,
                "product": product, "product_name": product_name(product)}  # fmt: skip
    if user is not None and not has_perm(user, organisation, KPIS_VIEW.key):
        return {"forbidden": True, "group": group.code, "kpis": []}
    start = today.replace(day=1) if period_kind == "mtd" else fiscal_year_start(organisation, today)
    period = Period(start, today)
    length = period.days
    compare = Period(start - dt.timedelta(days=length), start - dt.timedelta(days=1))
    body = grid_body(
        organisation, group, period, compare,
        preset="this_month" if period_kind == "mtd" else "ytd", compare_mode="previous",
        keys=chosen_keys(group.code, settings.get("kpis")),
        can_manage=user is not None and has_perm(user, organisation, KPIS_MANAGE.key),
    )  # fmt: skip
    keep = ("key", "name", "unit", "decimals", "direction", "value", "change", "status",
            "status_label", "threshold", "message", "reason", "default_formula")  # fmt: skip
    preset = "this_month" if period_kind == "mtd" else "ytd"
    return {
        "group": body["group"]["code"],
        "group_label": body["group"]["label"],
        "period_kind": period_kind,
        "period": body["period"],
        "compare": body["compare"],
        "kpis": [{k: row[k] for k in keep} | {"compare": row["compare"]} for row in body["kpis"]],
        "href": f"/o/{org}/reports/kpis?group={group.code}&preset={preset}",
    }


def register() -> None:
    """The widget in the K-05 library and its data service."""
    from numo9.dashboard.data import register_service
    from numo9.dashboard.widgets import LIBRARY, WidgetType

    LIBRARY[KEY] = WidgetType(
        KEY,
        _("Management KPIs"),
        _("Up to four management KPIs, month or year to date, with their threshold status."),
        "inventory.analytics.read",
        {"group": ("inventory", _group), "period": ("mtd", _period), "kpis": (None, _kpis)},
    )
    register_service(KEY, management_kpis)
