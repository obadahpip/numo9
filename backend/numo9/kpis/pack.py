"""The K-06 management-pack section hook (H-13-T10).

K-06 (management pack) is built in parallel and not available on this branch, so H-13 provides the
**section** as a small registry K-06 picks up: one ``PackSection`` per KPI group, key
``kpis.<group>`` (``kpis.inventory`` now; FN-05's ``finance`` group gets ``kpis.finance`` by
calling ``register_group_section``).

    from numo9.kpis.pack import SECTIONS
    for section in SECTIONS.values():
        body = section.build(organisation, start, end, compare="previous")

``PackSection.build(organisation, start, end, compare="previous" | "prior_year" | "none")`` → a
self-contained, translated section body:

- ``key``, ``title`` ("Management KPIs — Inventory"), ``feature`` (the group's key);
- ``available`` false with ``gate`` (feature, product, product name) when the organisation's
  package lacks the group's product — the pack shows the gate, never an error;
- ``period`` / ``compare`` dates, ``columns`` (KPI, Period, Compare, Change, Status, Formula) and
  ``rows`` grouped by ``section``: per KPI the key, name, value and compare value **with their
  unit** (n/a with the reason), the change, the status words, the formula kind ("Numo9 default" /
  "Client formula · version n") — the same figures as the dashboard (evaluation service + cache).

K-06 decides placement, ordering among its own sections and rendering (PDF / XLSX); the body is
plain data. When K-06 lands it imports ``SECTIONS`` (or calls ``sections_for(organisation)``) —
no change here is needed.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from django.utils.translation import gettext as _


@dataclass(frozen=True)
class PackSection:
    key: str
    group: str
    builder: Callable[..., dict[str, Any]]

    def build(
        self, organisation: Any, start: dt.date, end: dt.date, compare: str = "previous"
    ) -> dict[str, Any]:
        return self.builder(organisation, self.group, start, end, compare)


#: K-06 management-pack sections contributed by the KPI groups, by key.
SECTIONS: dict[str, PackSection] = {}


def _compare(start: dt.date, end: dt.date, mode: str) -> Any:
    from numo9.reports.parameters import DateRange, comparison_ranges

    from .evaluation import Period

    if mode == "none":
        return None
    [found] = comparison_ranges(DateRange(start, end), mode, 1)
    return Period(found.start, found.end)


def build_section(
    organisation: Any, group_code: str, start: dt.date, end: dt.date, compare: str = "previous"
) -> dict[str, Any]:
    from numo9.catalogue.drf import product_of
    from numo9.catalogue.entitlements import get_resolver
    from numo9.catalogue.texts import product_name

    from .evaluation import Period
    from .export import _formula_text
    from .presenter import display, grid_body
    from .registry import get_group

    group = get_group(group_code)
    title = _("Management KPIs — %(group)s") % {"group": str(group.label)}
    head = {"key": f"kpis.{group.code}", "title": title, "feature": group.feature}
    if not get_resolver().allows(organisation, group.feature):
        product = product_of(group.feature)
        return {**head, "available": False, "rows": [],
                "gate": {"feature": group.feature, "product": product,
                         "product_name": product_name(product)}}  # fmt: skip
    period = Period(start, end)
    other = _compare(start, end, compare)
    body = grid_body(organisation, group, period, other, compare_mode=compare)
    labels = {s["code"]: s["label"] for s in body["group"]["sections"]}
    rows = [
        {
            "key": kpi["key"],
            "section": labels.get(kpi["section"], kpi["section"]),
            "name": kpi["name"],
            "value": display(kpi["value"], kpi["unit"]),
            "reason": kpi["message"],
            "compare": display((kpi["compare"] or {}).get("value"), kpi["unit"])
            if kpi["compare"]
            else "",
            "change": kpi["change"] or "",
            "status": kpi["status_label"],
            "formula": _formula_text(kpi),
            "default_formula": kpi["default_formula"],
        }
        for kpi in body["kpis"]
    ]
    return {
        **head,
        "available": True,
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "compare": body["compare"],
        "columns": [_("KPI"), _("Period"), _("Compare"), _("Change"), _("Status"), _("Formula")],
        "rows": rows,
    }


def register_group_section(group_code: str) -> PackSection:
    """Contribute a KPI group's section to the management pack (idempotent)."""
    section = PackSection(f"kpis.{group_code}", group_code, build_section)
    SECTIONS[section.key] = section
    return section


def sections_for(organisation: Any) -> list[PackSection]:
    """Every contributed section (the pack shows a gated one with its gate)."""
    return list(SECTIONS.values())
