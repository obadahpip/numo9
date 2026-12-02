"""Shared helpers for the budgets tests (K-04)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.budgets.models import Budget, BudgetLine
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.ledger_helpers import account


def budget(organisation: Organisation, name: str = "FY2026 operating", **fields: Any) -> Budget:
    """Create and save a budget (fiscal year 2026 by default: Jan–Dec 2026 with the default
    31 December year end)."""
    fields.setdefault("fiscal_year", 2026)
    with org_context(organisation):
        made = Budget(organisation=organisation, name=name, **fields)
        made.save()
        return made


def line(
    target: Budget,
    acct: Account,
    month: int,
    amount: str | Decimal,
    project: Any = None,
    year: int = 2026,
) -> BudgetLine:
    with org_context(target.organisation):
        made = BudgetLine(
            organisation=target.organisation,
            budget=target,
            account=acct,
            project=project,
            period=dt.date(year, month, 1),
            amount=Decimal(amount),
        )
        made.save()
        return made


def chart(organisation: Organisation) -> dict[str, Account]:
    """A small income-statement chart: sales, job materials, rent, plus a bank and AR."""
    with org_context(organisation):
        return {
            "bank": account(organisation, "1000", "Chequing", subtype="bank"),
            "ar": account(organisation, "1200", "Accounts receivable", subtype="current_asset"),
            "sales": account(organisation, "4000", "Sales", subtype="revenue"),
            "materials": account(organisation, "5100", "Job materials"),
            "rent": account(organisation, "6100", "Rent"),
        }
