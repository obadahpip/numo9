"""Budget vs actual report (K-04-T07) in the K-01 report engine.

``budget_vs_actual`` (``/o/<org>/reports/budget-vs-actual``): per revenue / expense account (or
account and project) the **budget**, the **actual**, the **variance** (actual − budget) and the
**variance %** of a period (``numo9.budgets.variance``), with the sections Revenue and Expenses,
their totals and net income. Parameters:

- ``budget`` — a budget id; empty = the approved Revised budget of the fiscal year containing
  ``date_to`` (accounting book), else the approved Original, else the latest draft of that year;
- ``date_from`` / ``date_to`` — the runner's presets (default: this financial year); a period
  outside the budget's year gets a warning;
- ``compare`` — ``none``, ``previous`` (the previous period of the same length) or
  ``prior_year`` (the same period a year earlier): adds one **actual** column for it;
- ``project`` — a project code: budget and actual of that project only; ``by_project`` — one row
  per account and project.

Every account row carries, in its drill, the **assessment** — ``favourable`` / ``unfavourable`` /
``on_budget`` and its label, a word (the screen shows it as a labelled chip, colour only repeats
it) — and a drill per column: the **budget** figure drills to the budget lines behind it
(``kind = budget``: budget id, account, months, project — ``GET budgets/<id>/lines``), the
**actual** and comparison figures to the ledger lines (the K-01 drill-down in the budget's book,
narrowed to the project), the variance columns have none. Totals carry their assessment too.
Actuals come from the budget's book (K-07); the report is gated by ``accounting.budgets.read``.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.reports.engine import (
    Column,
    ParamSpec,
    ReportDefinition,
    ReportError,
    ReportRow,
    register,
)

ZERO = Decimal("0.00")
COMPARES = ("none", "previous", "prior_year")
ASSESSMENT_LABELS = {
    "favourable": gettext_lazy("Favourable"),
    "unfavourable": gettext_lazy("Unfavourable"),
    "on_budget": gettext_lazy("On budget"),
}


def default_budget(day: dt.date) -> Any:
    """The budget the report opens on (module docstring)."""
    from .models import Budget, BudgetStatus

    live = Budget.objects.filter(deleted_at__isnull=True, start_date__lte=day, end_date__gte=day)
    for status, version in (("approved", "revised"), ("approved", "original")):
        found = live.filter(status=status, version=version, book="accounting").first()
        if found is not None:
            return found
    return (
        live.filter(status=BudgetStatus.DRAFT).order_by("-updated_at").first()
        or Budget.objects.filter(deleted_at__isnull=True).exclude(status="archived").first()
    )


def _budget(params: dict[str, Any]) -> Any:
    from .models import Budget

    ref = (params.get("budget") or "").strip()
    if not ref:
        # None: no budget yet — the report runs empty with a warning (never a refusal).
        return default_budget(params["date_to"])
    import uuid

    try:
        uuid.UUID(ref)
    except ValueError:
        raise ReportError(f"{ref!r} isn't a budget id.", code="reports.param.invalid") from None
    found = Budget.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ReportError("There's no such budget.", code="budgets.report.unknown")
    return found


def _project(params: dict[str, Any]) -> Any:
    from numo9.projects.models import Project

    code = (params.get("project") or "").strip()
    if not code:
        return None
    found = Project.objects.filter(code__iexact=code, deleted_at__isnull=True).first()
    if found is None:
        raise ReportError(f"There's no project {code!r}.", code="budgets.report.project")
    return found


def _comparison(params: dict[str, Any]) -> tuple[dt.date, dt.date] | None:
    from numo9.reports.parameters import DateRange, comparison_ranges

    compare = params.get("compare") or "none"
    if compare == "none":
        return None
    span = comparison_ranges(DateRange(params["date_from"], params["date_to"]), compare, 1)[0]
    return span.start, span.end


@register
class BudgetVsActualReport(ReportDefinition):
    id = "budget_vs_actual"
    slug = "budget-vs-actual"
    name = gettext_lazy("Budget vs actual")
    description = gettext_lazy(
        "Budget, actual and variance by account for a period, with favourable and unfavourable "
        "variances labelled."
    )
    category = "financial"
    feature = "accounting.budgets.read"
    keywords = (
        gettext_lazy("budget variance"),
        gettext_lazy("BvA"),
        gettext_lazy("budget"),
        "budget par rapport au réel",
    )
    params = (
        ParamSpec("budget", "text"),
        ParamSpec("date_from", "date", required=True),
        ParamSpec("date_to", "date", required=True),
        ParamSpec("compare", "choice", "none", COMPARES),
        ParamSpec("project", "text"),
        ParamSpec("by_project", "bool", False),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        columns = [
            Column("budget", _("Budget")),
            Column("actual", _("Actual")),
            Column("variance", _("Variance")),
            Column("variance_pct", _("Variance %")),
        ]
        if (params.get("compare") or "none") != "none":
            label = (
                _("Prior year actual")
                if params["compare"] == "prior_year"
                else _("Previous period actual")
            )
            columns.append(Column("comparison", label))
        return columns

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from .variance import budget_vs_actual

        start: dt.date = params["date_from"]
        end: dt.date = params["date_to"]
        if end < start:
            raise ReportError("date_to is before date_from.", code="reports.param.invalid")
        budget = _budget(params)
        project = _project(params)
        if budget is None:
            return {"result": None, "compared": {}, "span": _comparison(params), "project": None}
        by_project = bool(params.get("by_project"))
        result = budget_vs_actual(
            budget, date_from=start, date_to=end, project=project, by_project=by_project
        )
        compared: dict[str, Decimal] = {}
        span = _comparison(params)
        if span is not None:
            earlier = budget_vs_actual(
                budget, date_from=span[0], date_to=span[1], project=project, by_project=by_project
            )
            compared = {row.key: row.actual for row in earlier.rows}
            compared["total:revenue"] = earlier.revenue.actual
            compared["total:expenses"] = earlier.expenses.actual
            compared["net_income"] = earlier.net.actual
        return {"result": result, "compared": compared, "span": span, "project": project}

    def _drill(self, data: dict[str, Any], row: Any, params: dict[str, Any]) -> dict[str, Any]:
        result = data["result"]
        project = row.project or data["project"]
        if project is not None:
            project_ref = project.code
        else:
            # A row without a project in a per-project report: the lines without one.
            project_ref = "none" if params.get("by_project") else ""
        budget = {
            "kind": "budget",
            "budget": str(result.budget.public_id),
            "account": row.account.code,
            "from": result.date_from,
            "to": result.date_to,
            "project": project_ref,
        }
        actual = {
            "account": row.account.code,
            "book": result.budget.book,
            "from": result.date_from,
            "to": result.date_to,
            "project": project_ref,
        }
        columns: list[dict[str, Any] | None] = [budget, actual, None, None]
        if data["span"] is not None:
            columns.append({**actual, "from": data["span"][0], "to": data["span"][1]})
        return {
            "assessment": row.assessment,
            "assessment_label": str(ASSESSMENT_LABELS[row.assessment]),
            "columns": columns,
        }

    def _values(self, figures: Any, key: str, data: dict[str, Any]) -> list[Decimal | None]:
        values: list[Decimal | None] = [
            figures.budget,
            figures.actual,
            figures.variance,
            figures.variance_pct,
        ]
        if data["span"] is not None:
            values.append(data["compared"].get(key, ZERO))
        return values

    def _total(self, figures: Any, key: str, label: str, data: dict[str, Any]) -> ReportRow:
        width = 5 if data["span"] is not None else 4
        return ReportRow(
            key,
            label,
            "total",
            self._values(figures, key, data),
            drill={
                "assessment": figures.assessment,
                "assessment_label": str(ASSESSMENT_LABELS[figures.assessment]),
                "columns": [None] * width,
            },
        )

    def rows(self, data: dict[str, Any], params: dict[str, Any]) -> list[ReportRow]:
        from .variance import BudgetVsActual

        result = data["result"]
        if result is None:  # no budget yet: the sections with zero totals
            result = BudgetVsActual(None, params["date_from"], params["date_to"], [])  # type: ignore[arg-type]
        rows: list[ReportRow] = []
        for kind, section, total_key, total_label, figures in (
            ("revenue", _("Revenue"), "total:revenue", _("Total revenue"), result.revenue),
            ("expense", _("Expenses"), "total:expenses", _("Total expenses"), result.expenses),
        ):
            rows.append(ReportRow(f"section:{kind}", section, "section"))
            for row in (r for r in result.rows if r.kind == kind):
                label = f"{row.account.code} · {row.account.name}"
                if row.project is not None:
                    label = f"{label} · {row.project.code}"
                elif params.get("by_project"):
                    none = _("No project")
                    label = f"{label} · {none}"
                rows.append(
                    ReportRow(
                        row.key,
                        label,
                        values=self._values(row, row.key, data),
                        level=1,
                        drill=self._drill(data, row, params),
                    )
                )
            rows.append(self._total(figures, total_key, total_label, data))
        return rows

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        """Net income = total revenue − total expenses, column by column; above budget is
        favourable."""
        from .variance import assess, variance_pct

        by_key = {row.key: row for row in rows}
        revenue = by_key["total:revenue"].values
        expenses = by_key["total:expenses"].values
        planned = (revenue[0] or ZERO) - (expenses[0] or ZERO)
        actual = (revenue[1] or ZERO) - (expenses[1] or ZERO)
        variance = actual - planned
        values: list[Decimal | None] = [planned, actual, variance, variance_pct(variance, planned)]
        if len(revenue) > 4:
            values.append((revenue[4] or ZERO) - (expenses[4] or ZERO))
        assessment = assess("net", variance)
        return [
            ReportRow(
                "net_income",
                _("Net income"),
                "total",
                values,
                drill={
                    "assessment": assessment,
                    "assessment_label": str(ASSESSMENT_LABELS[assessment]),
                    "columns": [None] * len(values),
                },
            )
        ]

    def alerts(self, organisation: Any, result: Any) -> list[dict[str, Any]]:
        params = result.params
        budget = _budget(params)
        if budget is None:
            return [
                {
                    "code": "budgets.report.no_budget",
                    "level": "warning",
                    "message": _("There's no budget yet: create one under Accounting › Budgets."),
                }
            ]
        if params["date_to"] >= budget.start_date and params["date_from"] <= budget.end_date:
            return []
        return [
            {
                "code": "budgets.report.outside_year",
                "level": "warning",
                "message": _(
                    "The period is outside FY%(year)s of %(budget)s: the budget column is zero."
                )
                % {"year": budget.fiscal_year, "budget": budget.name},
            }
        ]
