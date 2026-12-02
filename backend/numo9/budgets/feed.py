"""Remaining-budget feed of the E-01 commitment report (K-04-T08).

The commitment report (``numo9.purchases.commitments``) shows, per account, what has been ordered
and not billed. ``remaining_budget(organisation, account_ids, as_of)`` adds the budget side, as a
budget feed registered in ``BUDGET_FEEDS`` when this app loads (purchases never imports budgets):

- the budget used is ``commitment_budget(as_of)``: the **approved** budget of the **accounting
  book** whose fiscal year contains ``as_of`` — the Revised one if there is one, else the
  Original; no approved budget → no answer (the report's budget columns stay empty);
- per revenue / expense account: ``budget`` = the account's amounts for the whole fiscal year
  (every month, every project) — 0.00 for an account the budget doesn't plan, so spending on it
  shows as over budget — and ``spent`` = its posted actual from the start of the fiscal year to
  ``as_of`` in the accounting book, natural sign (expenses debits − credits, revenue credits −
  debits). Balance-sheet accounts (inventory bought on a PO) have no budget figures.

The report then computes **remaining = budget − spent − open commitments** per row.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db.models import F, Sum
from django.db.models.functions import Coalesce

from .models import BUDGET_ACCOUNT_TYPES, Budget, BudgetBook, BudgetLine, BudgetStatus

ZERO = Decimal("0.00")


def commitment_budget(as_of: dt.date) -> Budget | None:
    approved = Budget.objects.filter(
        deleted_at__isnull=True,
        status=BudgetStatus.APPROVED,
        book=BudgetBook.ACCOUNTING,
        start_date__lte=as_of,
        end_date__gte=as_of,
    )
    found: Budget | None = (
        approved.filter(version="revised").first() or approved.filter(version="original").first()
    )
    return found


def remaining_budget(organisation: Any, account_ids: list[int], as_of: dt.date) -> Any:
    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import Account
    from numo9.purchases.commitments import BudgetFigures
    from numo9.tenancy.context import org_context

    with org_context(organisation):
        budget = commitment_budget(as_of)
        if budget is None:
            return None
        kinds = dict(
            Account.objects.filter(pk__in=account_ids, type__in=BUDGET_ACCOUNT_TYPES).values_list(
                "pk", "type"
            )
        )
        planned = dict(
            BudgetLine.objects.filter(budget=budget, account_id__in=list(kinds))
            .values("account_id")
            .annotate(total=Coalesce(Sum("amount"), ZERO))
            .values_list("account_id", "total")
        )
        actual = dict(
            posted_lines(
                budget.book, date_from=budget.start_date, date_to=as_of, accounts=list(kinds)
            )
            .values("account_id")
            .annotate(net=Coalesce(Sum(F("debit") - F("credit")), ZERO))
            .values_list("account_id", "net")
        )
        figures = {
            pk: (
                planned.get(pk, ZERO),
                -actual.get(pk, ZERO) if kind == "revenue" else actual.get(pk, ZERO),
            )
            for pk, kind in kinds.items()
        }
        return BudgetFigures(
            budget={
                "id": str(budget.public_id),
                "name": budget.name,
                "fiscal_year": budget.fiscal_year,
                "version": budget.version,
                "url": f"/o/{organisation.public_id}/accounting/budgets/{budget.public_id}",
            },
            accounts=figures,
        )
