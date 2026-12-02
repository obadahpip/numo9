"""Budget grid service (K-04-T05): read and write a budget's amounts as a grid.

A **grid** is one row per (account, project) — the project is the tracking dimension, empty = the
whole account — with one amount per month of the budget (``Budget.months``):

- ``read_grid(budget)`` → ``Grid(months, rows)``, rows in account-code order (revenue first),
  then project code; a row's amounts are ``Decimal`` (0.00 for a month without a line);
- ``save_grid(budget, rows, actor=…)`` — **replaces** the budget's lines with the rows given
  (a row left out is removed; a zero month is no line), in one transaction, after checking every
  row: the account (public id or code; a revenue or expense account), the project (public id or
  code, optional), the amounts (one per month, numbers with at most 2 decimals) and no
  (account, project) twice. Every problem is reported at once — ``GridError.problems``: ``{row,
  field, code, message}`` (``row`` counts from 1) — and nothing is written. Only a draft budget
  takes amounts (``budgets.budget.locked``). One audit event ``budgets.budget.lines_saved`` with
  the number of rows and lines and the grid total;
- ``copy_lines(source, target)`` — a new budget from another (a Revised from the Original): the
  amounts of the months both budgets have;
- ``set_status(budget, status)`` — Draft → Approved (approve), Approved → Draft (reopen), any →
  Archived, Archived → Draft; the one-approved rule names the other budget.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.audit import service as audit

from .models import BUDGET_ACCOUNT_TYPES, Budget, BudgetError, BudgetLine, BudgetStatus

ZERO = Decimal("0.00")
TRANSITIONS: dict[str, frozenset[str]] = {
    BudgetStatus.DRAFT: frozenset({BudgetStatus.APPROVED, BudgetStatus.ARCHIVED}),
    BudgetStatus.APPROVED: frozenset({BudgetStatus.DRAFT, BudgetStatus.ARCHIVED}),
    BudgetStatus.ARCHIVED: frozenset({BudgetStatus.DRAFT}),
}


@dataclass
class GridRow:
    account: Any
    project: Any
    amounts: list[Decimal]

    @property
    def total(self) -> Decimal:
        return sum(self.amounts, ZERO)


@dataclass
class Grid:
    months: list[dt.date]
    rows: list[GridRow] = field(default_factory=list)


class GridError(BudgetError):
    """Rows of a grid that can't be saved; ``problems`` lists them all."""

    def __init__(self, problems: list[dict[str, Any]]) -> None:
        super().__init__({"rows": [p["message"] for p in problems]}, code="budgets.grid.invalid")
        self.problems = problems


def _sort_key(row: GridRow) -> tuple[Any, ...]:
    project = "" if row.project is None else row.project.code.lower()
    return (row.account.type != "revenue", row.account.code, project)


def read_grid(budget: Budget) -> Grid:
    months = budget.months
    at = {month: i for i, month in enumerate(months)}
    rows: dict[tuple[int, int | None], GridRow] = {}
    for item in BudgetLine.objects.filter(budget=budget).select_related("account", "project"):
        key = (item.account_id, item.project_id)
        row = rows.get(key)
        if row is None:
            row = rows[key] = GridRow(item.account, item.project, [ZERO] * len(months))
        if item.period in at:
            row.amounts[at[item.period]] = item.amount
    return Grid(months, sorted(rows.values(), key=_sort_key))


def _uuid(value: str) -> bool:
    import uuid

    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


def find_account(ref: Any) -> Any:
    from numo9.ledger.models import Account

    text = str(ref or "").strip()
    if not text:
        return None
    live = Account.objects.filter(deleted_at__isnull=True)
    if _uuid(text):
        found = live.filter(public_id=text).first()
        if found is not None:
            return found
    return live.filter(code__iexact=text).first()


def find_project(ref: Any) -> Any:
    from numo9.projects.models import Project

    text = str(ref or "").strip()
    if not text:
        return None
    live = Project.objects.filter(deleted_at__isnull=True)
    if _uuid(text):
        found = live.filter(public_id=text).first()
        if found is not None:
            return found
    return live.filter(code__iexact=text).first()


def parse_amount(value: Any) -> Decimal:
    """A cell: empty → 0; a number with at most 2 decimals (``1,000.50`` and ``(250)`` read)."""
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        amount = value
    else:
        text = str(value).strip().replace(",", "").replace("$", "").replace(" ", "")
        if not text:
            return ZERO
        negative = text.startswith("(") and text.endswith(")")
        text = text.strip("()")
        try:
            amount = Decimal(text)
        except InvalidOperation:
            raise ValueError(text) from None
        if negative:
            amount = -amount
    if not amount.is_finite() or amount != amount.quantize(Decimal("0.01")):
        raise ValueError(str(value))
    if abs(amount) >= Decimal("1e16"):
        raise ValueError(str(value))
    return amount.quantize(Decimal("0.01"))


def check_rows(budget: Budget, rows: Sequence[dict[str, Any]]) -> list[GridRow]:
    """``rows`` — ``{account, project, amounts}`` each — checked and resolved (module docstring);
    raises ``GridError`` with every problem."""
    width = len(budget.months)
    problems: list[dict[str, Any]] = []
    out: list[GridRow] = []
    seen: dict[tuple[int, int | None], int] = {}

    def problem(number: int, name: str, code: str, message: str) -> None:
        problems.append({"row": number, "field": name, "code": code, "message": message})

    for number, raw in enumerate(rows, start=1):
        account = find_account(raw.get("account"))
        if account is None:
            problem(
                number,
                "account",
                "budgets.grid.account",
                _("Row %(row)s: there's no account %(account)s.")
                % {"row": number, "account": raw.get("account") or "—"},
            )
            continue
        if account.type not in BUDGET_ACCOUNT_TYPES:
            problem(
                number,
                "account",
                "budgets.line.account_type",
                _("Row %(row)s: %(account)s isn't a revenue or expense account.")
                % {"row": number, "account": account.code},
            )
            continue
        project = None
        if raw.get("project"):
            project = find_project(raw.get("project"))
            if project is None:
                problem(
                    number,
                    "project",
                    "budgets.grid.project",
                    _("Row %(row)s: there's no project %(project)s.")
                    % {"row": number, "project": raw.get("project")},
                )
                continue
        values = list(raw.get("amounts") or [])
        if len(values) > width:
            problem(
                number,
                "amounts",
                "budgets.grid.months",
                _("Row %(row)s: the budget has %(months)s months, not %(given)s.")
                % {"row": number, "months": width, "given": len(values)},
            )
            continue
        amounts: list[Decimal] = []
        for month, value in zip(
            budget.months, values + [None] * (width - len(values)), strict=True
        ):
            try:
                amounts.append(parse_amount(value))
            except ValueError:
                problem(
                    number,
                    "amounts",
                    "budgets.grid.amount",
                    _("Row %(row)s, %(month)s: %(value)s isn't an amount (2 decimals at most).")
                    % {"row": number, "month": month.strftime("%Y-%m"), "value": value},
                )
                amounts.append(ZERO)
        key = (account.pk, project.pk if project else None)
        if key in seen:
            problem(
                number,
                "account",
                "budgets.grid.duplicate",
                _("Row %(row)s repeats row %(first)s (%(account)s%(project)s).")
                % {
                    "row": number,
                    "first": seen[key],
                    "account": account.code,
                    "project": f" · {project.code}" if project else "",
                },
            )
            continue
        seen[key] = number
        out.append(GridRow(account, project, amounts))
    if problems:
        raise GridError(problems)
    return out


def _locked(budget: Budget) -> BudgetError:
    return BudgetError.on(
        "budget",
        _("%(budget)s is %(status)s, so its amounts can't change. Set it back to draft.")
        % {"budget": budget.name, "status": str(BudgetStatus(budget.status).label).lower()},
        "budgets.budget.locked",
    )


def _write(budget: Budget, rows: Iterable[GridRow]) -> int:
    months = budget.months
    lines = [
        BudgetLine(
            organisation=budget.organisation,
            budget=budget,
            account=row.account,
            project=row.project,
            period=month,
            amount=amount,
        )
        for row in rows
        for month, amount in zip(months, row.amounts, strict=True)
        if amount != 0
    ]
    BudgetLine.objects.filter(budget=budget).delete()
    BudgetLine.objects.bulk_create(lines)
    return len(lines)


def save_grid(budget: Budget, rows: Sequence[dict[str, Any]], *, actor: Any = None) -> Grid:
    if not budget.editable:
        raise _locked(budget)
    checked = check_rows(budget, rows)
    with transaction.atomic():
        Budget.objects.select_for_update().filter(pk=budget.pk).first()
        count = _write(budget, checked)
        audit.record(
            "budgets.budget.lines_saved",
            obj=budget,
            meta={
                "rows": len(checked),
                "lines": count,
                "total": f"{sum((r.total for r in checked), ZERO):.2f}",
            },
            actor=actor,
        )
    return read_grid(budget)


def copy_lines(source: Budget, target: Budget) -> int:
    """The amounts of ``source`` in ``target``'s months (a Revised from the Original)."""
    if not target.editable:
        raise _locked(target)
    months = set(target.months)
    lines = [
        BudgetLine(
            organisation=target.organisation,
            budget=target,
            account_id=item.account_id,
            project_id=item.project_id,
            period=item.period,
            amount=item.amount,
        )
        for item in BudgetLine.objects.filter(budget=source)
        if item.period in months
    ]
    BudgetLine.objects.bulk_create(lines)
    return len(lines)


def set_status(budget: Budget, status: str) -> Budget:
    if status == budget.status:
        return budget
    if status not in TRANSITIONS.get(budget.status, frozenset()):
        raise BudgetError.on(
            "status",
            _("A %(current)s budget can't become %(status)s.")
            % {
                "current": str(BudgetStatus(budget.status).label).lower(),
                "status": str(BudgetStatus(status).label).lower()
                if status in BudgetStatus.values
                else status,
            },
            "budgets.budget.transition",
        )
    budget.status = status
    budget.save()
    return budget
