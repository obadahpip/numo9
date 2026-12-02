"""Fill helpers of the budget grid (K-04-T03).

Every helper answers **amounts** for the months of a budget (one per month, in order, 2
decimals); nothing is saved — the grid shows them as a preview and Save writes them (K-04-T06):

- ``spread_even(total, n)`` — the annual ``total`` in ``n`` equal months: 12,000.00 → 1,000.00 a
  month. Cents that don't divide go to the **last** month, so the months always add up to the
  total exactly (1,000.00 / 12 → 83.33 × 11 + 83.37);
- ``spread_seasonal(total, weights)`` — the total in proportion to ``weights`` (last year's actual
  of each month, by size); rounding cents to the last month again. Without any activity last year
  (every weight zero) it spreads evenly — the helper never divides by zero;
- ``change_by_percent(amounts, percent)`` — each month × (1 + percent / 100), half-up to the cent
  (−100 % empties the row; below −100 % is refused);
- ``last_year_actuals(budget, rows)`` — per (account, project) row, the actuals of the same months
  one year earlier in the **budget's book** (posted and reversed lines only, ``numo9.ledger
  .balances``), in the account's natural sign: revenue = credits − debits, expenses = debits −
  credits — the sign budget amounts are entered in. A row with a project reads that project's
  lines; a row without one reads the whole account.

``fill(budget, helper, rows, percent=…, total=…)`` runs one helper over grid rows ``{account,
project, amounts}`` and answers the same rows with the proposed amounts.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import F, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.utils.translation import gettext_lazy as _

from .models import Budget, BudgetError

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
HELPERS = ("copy_actuals", "percent", "spread_even", "spread_seasonal")


def _cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, ROUND_HALF_UP)


def spread_even(total: Decimal, months: int) -> list[Decimal]:
    if months <= 0:
        return []
    total = _cents(Decimal(total))
    each = (total / months).quantize(CENT, ROUND_DOWN)  # toward zero
    amounts = [each] * months
    amounts[-1] = total - each * (months - 1)
    return amounts


def spread_seasonal(total: Decimal, weights: Sequence[Decimal]) -> list[Decimal]:
    sizes = [abs(Decimal(w)) for w in weights]
    whole = sum(sizes, ZERO)
    if not sizes:
        return []
    if whole == 0:
        return spread_even(total, len(sizes))
    total = _cents(Decimal(total))
    amounts = [_cents(total * size / whole) for size in sizes]
    amounts[-1] += total - sum(amounts, ZERO)
    return amounts


def change_by_percent(amounts: Sequence[Decimal], percent: Decimal) -> list[Decimal]:
    percent = Decimal(percent)
    if percent < -100:
        raise BudgetError.on(
            "percent", _("A change can't be below −100 %."), "budgets.fill.percent"
        )
    factor = 1 + percent / 100
    return [_cents(Decimal(a) * factor) for a in amounts]


def _year_back(day: dt.date) -> dt.date:
    try:
        return day.replace(year=day.year - 1)
    except ValueError:  # 29 February
        return day.replace(year=day.year - 1, day=28)


@dataclass(frozen=True)
class RowKey:
    account_id: int
    project_id: int | None


def last_year_actuals(budget: Budget, rows: Sequence[RowKey]) -> dict[RowKey, list[Decimal]]:
    """Actuals of the same months a year earlier, per row (module docstring)."""
    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import Account

    months = budget.months
    start, end = _year_back(budget.start_date), _year_back(budget.end_date)
    month_index = {_year_back(m).replace(day=1): i for i, m in enumerate(months)}
    account_ids = sorted({row.account_id for row in rows})
    signs = {
        pk: (-1 if kind == "revenue" else 1)
        for pk, kind in Account.objects.filter(pk__in=account_ids).values_list("pk", "type")
    }
    lines = posted_lines(budget.book, date_from=start, date_to=end, accounts=account_ids)
    grouped = (
        lines.annotate(month=TruncMonth("date"))
        .values("account_id", "project_id", "month")
        .annotate(net=Coalesce(Sum(F("debit") - F("credit")), ZERO))
        .order_by()
    )
    by_project: dict[tuple[int, int | None, dt.date], Decimal] = {}
    by_account: dict[tuple[int, dt.date], Decimal] = {}
    for item in grouped:
        month = item["month"]
        month = month.date() if isinstance(month, dt.datetime) else month
        by_project[(item["account_id"], item["project_id"], month)] = item["net"]
        key = (item["account_id"], month)
        by_account[key] = by_account.get(key, ZERO) + item["net"]
    answer: dict[RowKey, list[Decimal]] = {}
    for row in rows:
        sign = signs.get(row.account_id, 1)
        values = [ZERO] * len(months)
        for month, i in month_index.items():
            if row.project_id is None:
                net = by_account.get((row.account_id, month), ZERO)
            else:
                net = by_project.get((row.account_id, row.project_id, month), ZERO)
            values[i] = _cents(sign * net)
        answer[row] = values
    return answer


def _amounts(raw: Any, width: int) -> list[Decimal]:
    values = [Decimal(str(v)) if v not in (None, "") else ZERO for v in (raw or [])]
    return (values + [ZERO] * width)[:width]


def fill(
    budget: Budget,
    helper: str,
    rows: Sequence[dict[str, Any]],
    *,
    percent: Decimal | None = None,
    total: Decimal | None = None,
) -> list[dict[str, Any]]:
    """Run ``helper`` over ``rows`` — each ``{"key": RowKey, "amounts": [...]}`` — and answer
    ``{"key", "amounts"}`` with the proposed amounts (nothing saved)."""
    if helper not in HELPERS:
        raise BudgetError.on(
            "helper",
            _("Choose one of: %(helpers)s."),
            "budgets.fill.helper",
            helpers=", ".join(HELPERS),
        )
    width = len(budget.months)
    keys = [row["key"] for row in rows]
    needs_actuals = helper in ("copy_actuals", "spread_seasonal")
    actuals = last_year_actuals(budget, keys) if needs_actuals else {}
    if helper == "percent" and percent is None:
        raise BudgetError.on("percent", _("Give the change in %."), "budgets.fill.percent")
    out = []
    for row in rows:
        current = _amounts(row.get("amounts"), width)
        row_total = sum(current, ZERO) if total is None else Decimal(total)
        if helper == "copy_actuals":
            amounts = actuals[row["key"]]
        elif helper == "percent":
            amounts = change_by_percent(current, Decimal(percent or 0))
        elif helper == "spread_even":
            amounts = spread_even(row_total, width)
        else:
            amounts = spread_seasonal(row_total, actuals[row["key"]])
        out.append({"key": row["key"], "amounts": amounts})
    return out
