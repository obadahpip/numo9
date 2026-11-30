"""Project P&L report (J-01-T10) in the K-01 report engine.

``project_pnl`` (``/o/<org>/reports/project-pnl``): one row per project with revenue, direct cost,
time cost, margin and margin % for a date range — the same query as the project page
(``numo9.projects.pnl.project_pnls``), so a project's row equals its page for the same range.
Parameters: ``date_from`` / ``date_to`` (required), ``project`` (a code, optional: one project),
``status`` (``open`` — every status but archived, the default — or one status, or ``all``) and
``tracking`` (``category:option`` pairs, comma-separated, as the other reports: only lines whose
tracking matches) and ``book`` (``accounting``, the default and the project page's, or ``tax``).
Projects without a line in the range are left out. Totals: revenue, direct
cost, time cost and margin summed; the margin % of the totals.

Gated by the projects feature key (``accounting.projects.read``: part of Accounting, gap #51).
Figures drill from the project page (its lines panel), not from the report.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.reports.engine import (
    Column,
    ParamSpec,
    ReportDefinition,
    ReportError,
    ReportRow,
    register,
)

ZERO = Decimal("0.00")
STATUS_CHOICES = ("open", "all", "active", "on_hold", "completed", "archived")


def parse_tracking(value: str | None) -> dict[str, list[str]]:
    """``"region:East,region:West"`` → ``{"region": ["East", "West"]}``."""
    chosen: dict[str, list[str]] = {}
    for pair in (value or "").split(","):
        if ":" in pair:
            category, option = pair.split(":", 1)
            chosen.setdefault(category.strip(), []).append(option.strip())
    return chosen


def _pct(margin: Decimal, revenue: Decimal) -> Decimal | None:
    if not revenue:
        return None
    return (margin / revenue * 100).quantize(Decimal("0.1"), ROUND_HALF_UP)


@register
class ProjectPnlReport(ReportDefinition):
    id = "project_pnl"
    slug = "project-pnl"
    name = _("Project profit and loss")
    description = _("Revenue, direct costs, time costs and margin of each project for a period.")
    category = "financial"
    feature = "accounting.projects.read"
    keywords = (_("project P&L"), _("job costing"), _("project profitability"), "projets")
    params = (
        ParamSpec("date_from", "date", required=True),
        ParamSpec("date_to", "date", required=True),
        ParamSpec("project", "text"),
        ParamSpec("status", "choice", "open", STATUS_CHOICES),
        ParamSpec("tracking", "text"),
        ParamSpec("book", "choice", "accounting", ("accounting", "tax")),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column("revenue", str(_("Revenue"))),
            Column("direct_cost", str(_("Direct costs"))),
            Column("time_cost", str(_("Time at cost"))),
            Column("margin", str(_("Margin"))),
            Column("margin_pct", str(_("Margin %"))),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from numo9.reports.parameters import tracking_filter

        from .models import Project, ProjectStatus
        from .pnl import project_pnls

        start: dt.date = params["date_from"]
        end: dt.date = params["date_to"]
        if end < start:
            raise ReportError("date_to is before date_from.", code="reports.param.invalid")
        projects = Project.objects.filter(deleted_at__isnull=True)
        if params.get("project"):
            projects = projects.filter(code__iexact=str(params["project"]).strip())
        status = params.get("status") or "open"
        if status == "open":
            projects = projects.exclude(status=ProjectStatus.ARCHIVED)
        elif status != "all":
            projects = projects.filter(status=status)
        by_id = {p.pk: p for p in projects}
        tracking = parse_tracking(params.get("tracking"))
        found = project_pnls(
            date_from=start,
            date_to=end,
            tracking=tracking_filter(tracking) if tracking else None,
            book=params.get("book") or "accounting",
        )
        rows = [(by_id[pk], pnl) for pk, pnl in found.items() if pk in by_id]
        return sorted(rows, key=lambda pair: pair[0].code.lower())

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        return [
            ReportRow(
                key=f"project:{project.code}",
                label=f"{project.code} · {project.name}",
                values=[pnl.revenue, pnl.direct_cost, pnl.time_cost, pnl.margin, pnl.margin_pct],
            )
            for project, pnl in data
        ]

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        sums = [sum((r.values[i] or ZERO for r in rows), ZERO) for i in range(4)]
        return [ReportRow("total", str(_("Total")), "total", [*sums, _pct(sums[3], sums[0])])]
