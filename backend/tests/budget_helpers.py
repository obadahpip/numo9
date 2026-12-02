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


def bva_books(name: str = "Maple & Pine Supply Co.") -> dict[str, Any]:
    """An organisation with an approved FY2026 budget and posted actuals whose comparison is known:

    =================  ======================  ===========  ===========  ============
    account            budget (Jan–Mar 2026)    actual        variance     assessment
    =================  ======================  ===========  ===========  ============
    4000 Sales         3 × 10,000 + 2,000       31,500.00     −500.00      unfavourable
      of it RENO-24    Feb 2,000                1,200.00      −800.00      unfavourable
    5100 Materials     3 × 1,000 = 3,000        2,750.00      −250.00      favourable
    6100 Rent          3 × 2,500 = 7,500        7,500.00      0.00         on budget
    6200 Advertising   — (not budgeted)         300.00        300.00       unfavourable
    =================  ======================  ===========  ===========  ============

    (The RENO-24 budget line is on top of the account's own 30,000: sales budget 32,000.)
    Also posted: an April sale of 9,999 (outside Q1), a reversed 500 of materials (nets to zero),
    a draft (never counts) and an accounting-only rent accrual of 100 in March (in the
    accounting book only: the tax book's rent actual is 7,400).
    """
    import datetime as dt

    from numo9.ledger.services import post_journal, reverse, save_draft
    from numo9.ledger.validation import JournalSpec, LineSpec
    from tests.project_helpers import project

    org = Organisation.objects.create(name=name)
    accounts = chart(org)
    with org_context(org):
        advertising = account(org, "6200", "Advertising")
    reno = project(org)
    made = budget(org, status="draft")
    for month in (1, 2, 3):
        line(made, accounts["sales"], month, "10000")
        line(made, accounts["materials"], month, "1000")
        line(made, accounts["rent"], month, "2500")
    line(made, accounts["sales"], 2, "2000", project=reno)
    line(made, accounts["sales"], 4, "10000")  # April: outside Q1
    d = Decimal
    with org_context(org):

        def post(day: dt.date, *lines: LineSpec) -> Any:
            return post_journal(JournalSpec(date=day, lines=lines))

        post(
            dt.date(2026, 1, 15),
            LineSpec(accounts["ar"], debit=d("30300")),
            LineSpec(accounts["sales"], credit=d("29100")),
            LineSpec(accounts["sales"], credit=d("1200"), project=reno),
        )
        post(
            dt.date(2026, 3, 2),
            LineSpec(accounts["ar"], debit=d("1200")),
            LineSpec(accounts["sales"], credit=d("1200")),
        )
        post(
            dt.date(2026, 4, 2),
            LineSpec(accounts["ar"], debit=d("9999")),
            LineSpec(accounts["sales"], credit=d("9999")),
        )
        post(
            dt.date(2026, 2, 3),
            LineSpec(accounts["materials"], debit=d("2750")),
            LineSpec(accounts["bank"], credit=d("2750")),
        )
        wrong = post(
            dt.date(2026, 2, 4),
            LineSpec(accounts["materials"], debit=d("500")),
            LineSpec(accounts["bank"], credit=d("500")),
        )
        reverse(wrong, date=dt.date(2026, 2, 5))
        for month in (1, 2):
            post(
                dt.date(2026, month, 1),
                LineSpec(accounts["rent"], debit=d("2500")),
                LineSpec(accounts["bank"], credit=d("2500")),
            )
        post(
            dt.date(2026, 3, 1),
            LineSpec(accounts["rent"], debit=d("2400")),
            LineSpec(accounts["bank"], credit=d("2400")),
        )
        post(
            dt.date(2026, 3, 31),
            LineSpec(accounts["rent"], debit=d("100"), book="accounting"),
            LineSpec(accounts["bank"], credit=d("100"), book="accounting"),
        )
        post(
            dt.date(2026, 3, 10),
            LineSpec(advertising, debit=d("300")),
            LineSpec(accounts["bank"], credit=d("300")),
        )
        save_draft(
            JournalSpec(
                date=dt.date(2026, 3, 11),
                lines=(
                    LineSpec(advertising, debit=d("1000")),
                    LineSpec(accounts["bank"], credit=d("1000")),
                ),
            )
        )
        made.status = "approved"
        made.save()
    return {"org": org, "budget": made, "reno": reno, "advertising": advertising, **accounts}
