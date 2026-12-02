"""Budget vs actual (K-04-T04): budget, actual, variance and its assessment per account.

``budget_vs_actual(budget, date_from=…, date_to=…, project=…, by_project=False)`` →
``BudgetVsActual(rows, revenue, expenses, net)``:

- the range defaults to the budget's fiscal year; a budget month counts when its first day is in
  ``[first day of date_from's month, date_to]`` (budgets are monthly), actuals are the posted (and
  reversed) lines dated in the range, **in the budget's book** (``numo9.ledger.balances``: the
  accounting book = lines in both books + accounting-only lines, K-07);
- both figures are in the account's **natural sign** — revenue = credits − debits, expenses =
  debits − credits — so a budget typed as 10,000 of sales compares with 10,000 of sales;
- **variance = actual − budget**; ``variance_pct`` = variance / budget × 100 to one decimal (none
  when the budget is zero);
- the **assessment** depends on the account type and is a word, not a colour: revenue above budget
  and expenses below budget are ``favourable``, the opposite ``unfavourable``, a zero variance
  ``on_budget``;
- rows: every revenue / expense account with a budget amount or an actual in the range (so
  unbudgeted spending shows with a zero budget), revenue first, by code; with ``by_project`` one
  row per account and project (lines without a project are the row without one); ``project``
  limits both budget and actual to that project's lines;
- totals: revenue, expenses and **net income** (revenue − expenses; above budget is favourable).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import F, Sum
from django.db.models.functions import Coalesce

from .models import BUDGET_ACCOUNT_TYPES, Budget, BudgetLine

ZERO = Decimal("0.00")
FAVOURABLE = "favourable"
UNFAVOURABLE = "unfavourable"
ON_BUDGET = "on_budget"
ASSESSMENTS = (FAVOURABLE, UNFAVOURABLE, ON_BUDGET)


def assess(kind: str, variance: Decimal) -> str:
    """``favourable`` / ``unfavourable`` / ``on_budget`` of a variance on a ``kind`` row
    (``revenue``, ``expense``, or ``net`` — net income reads like revenue)."""
    if variance == 0:
        return ON_BUDGET
    more_is_better = kind != "expense"
    return FAVOURABLE if (variance > 0) == more_is_better else UNFAVOURABLE


def variance_pct(variance: Decimal, budget: Decimal) -> Decimal | None:
    if not budget:
        return None
    return (variance / abs(budget) * 100).quantize(Decimal("0.1"), ROUND_HALF_UP)


@dataclass
class Figures:
    kind: str
    budget: Decimal = ZERO
    actual: Decimal = ZERO

    @property
    def variance(self) -> Decimal:
        return self.actual - self.budget

    @property
    def variance_pct(self) -> Decimal | None:
        return variance_pct(self.variance, self.budget)

    @property
    def assessment(self) -> str:
        return assess(self.kind, self.variance)

    @property
    def favourable(self) -> bool | None:
        found = self.assessment
        return None if found == ON_BUDGET else found == FAVOURABLE


@dataclass
class VarianceRow(Figures):
    account: Any = None
    project: Any = None

    @property
    def key(self) -> str:
        project = f":{self.project.code}" if self.project is not None else ""
        return f"account:{self.account.code}{project}"


@dataclass
class BudgetVsActual:
    budget: Budget
    date_from: dt.date
    date_to: dt.date
    rows: list[VarianceRow]
    revenue: Figures = field(default_factory=lambda: Figures("revenue"))
    expenses: Figures = field(default_factory=lambda: Figures("expense"))

    @property
    def net(self) -> Figures:
        return Figures(
            "net",
            self.revenue.budget - self.expenses.budget,
            self.revenue.actual - self.expenses.actual,
        )


def budget_vs_actual(
    budget: Budget,
    *,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    project: Any = None,
    by_project: bool = False,
) -> BudgetVsActual:
    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import Account
    from numo9.projects.models import Project

    start = date_from or budget.start_date
    end = date_to or budget.end_date
    split = by_project or project is not None
    accounts = {
        a.pk: a
        for a in Account.objects.filter(type__in=BUDGET_ACCOUNT_TYPES, deleted_at__isnull=True)
    }
    planned = BudgetLine.objects.filter(
        budget=budget, period__gte=start.replace(day=1), period__lte=end
    )
    actual = posted_lines(budget.book, date_from=start, date_to=end, accounts=list(accounts))
    if project is not None:
        planned = planned.filter(project=project)
        actual = actual.filter(project=project)
    group = ("account_id", "project_id") if split else ("account_id",)
    figures: dict[tuple[int, int | None], tuple[Decimal, Decimal]] = {}
    for item in planned.values(*group).annotate(total=Coalesce(Sum("amount"), ZERO)).order_by():
        key = (item["account_id"], item.get("project_id"))
        figures[key] = (item["total"], ZERO)
    for item in (
        actual.values(*group).annotate(net=Coalesce(Sum(F("debit") - F("credit")), ZERO)).order_by()
    ):
        key = (item["account_id"], item.get("project_id"))
        account = accounts[item["account_id"]]
        natural = -item["net"] if account.type == "revenue" else item["net"]
        figures[key] = (figures.get(key, (ZERO, ZERO))[0], natural)
    projects = {p.pk: p for p in Project.objects.filter(pk__in={k[1] for k in figures if k[1]})}
    rows = []
    for (account_id, project_id), (planned_total, actual_total) in figures.items():
        found = accounts.get(account_id)
        if found is None or (planned_total == 0 and actual_total == 0):
            continue
        rows.append(
            VarianceRow(
                found.type,
                planned_total,
                actual_total,
                account=found,
                project=projects.get(project_id) if project_id else None,
            )
        )
    rows.sort(
        key=lambda r: (
            r.kind != "revenue",
            r.account.code,
            "" if r.project is None else r.project.code.lower(),
        )
    )
    result = BudgetVsActual(budget, start, end, rows)
    for row in rows:
        side = result.revenue if row.kind == "revenue" else result.expenses
        side.budget += row.budget
        side.actual += row.actual
    return result
