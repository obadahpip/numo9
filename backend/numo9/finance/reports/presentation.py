"""Balance-sheet presentation hook (FN-05-T08, ASPE 1510): the current portion of long-term debt.

``current_portions(organisation, accounts, balances, dates, book)`` — registered in
``reports.statements.CURRENT_PORTION_HOOKS`` by ``FinanceConfig.ready``; the K-02 balance sheet
calls it with the balances it already read. For every borrowed loan whose loan account is a
**long-term** liability (sub-type ``non_current_liability``) and every balance-sheet date, the
loan's closing balance in the book (from those balances) is split exactly as the loan continuity
splits it (``continuity.split_current``: closing less the active schedule's principal due after 12
months, FX at the date's rate); a current portion above 0 is returned as ``CurrentPortion(account,
column, amount, label)``. The balance sheet moves that amount from the account's long-term row to a
current-liability row "Current portion of long-term debt — <loan>" with a note. **Presentation
only**: nothing posts, the trial balance and the balance-sheet totals are unchanged. Loans on a
current account (lines of credit, shareholder loans) are already current and are not touched.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from numo9.tenancy.context import org_context

ZERO = Decimal("0.00")
LONG_TERM = "non_current_liability"


@dataclass(frozen=True)
class CurrentPortion:
    account: Any
    column: int
    amount: Decimal
    label: str


def current_portions(
    organisation: Any,
    accounts: list[Any],
    balances: dict[int, list[Decimal]],
    dates: list[dt.date],
    book: str = "accounting",
) -> list[CurrentPortion]:
    from numo9.currencies.rates import base_currency
    from numo9.finance.models import Loan, LoanDirection, LoanStatus

    from .continuity import LoanRoll, split_current, start_of

    long_term = {a.pk: a for a in accounts if a.subtype == LONG_TERM}
    if not long_term or not dates:
        return []
    with org_context(organisation):
        loans = list(
            Loan.objects.filter(
                direction=LoanDirection.BORROWED,
                loan_account__in=list(long_term),
                deleted_at__isnull=True,
            )
            .exclude(status=LoanStatus.DRAFT)
            .select_related("loan_account")
            .order_by("pk")
        )
    if not loans:
        return []
    base = base_currency(organisation).upper()
    found: list[CurrentPortion] = []
    seen: set[int] = set()
    for loan in loans:
        if loan.loan_account_id in seen:  # one loan per account (continuity rule)
            continue
        seen.add(loan.loan_account_id)
        figures = balances.get(loan.loan_account_id) or [ZERO] * len(dates)
        for column, day in enumerate(dates):
            start = start_of(loan)
            closing = -figures[column]
            if closing <= 0 or (start is not None and start > day):
                continue
            roll = LoanRoll(loan, opening=closing)
            split_current(organisation, roll, day, base, lambda code, message: None)
            if roll.current > 0:
                found.append(
                    CurrentPortion(
                        long_term[loan.loan_account_id], column, roll.current, loan.label
                    )  # fmt: skip
                )
    return found


def register() -> None:
    from numo9.reports.statements import CURRENT_PORTION_HOOKS

    if current_portions not in CURRENT_PORTION_HOOKS:
        CURRENT_PORTION_HOOKS.append(current_portions)


__all__ = ["CurrentPortion", "current_portions", "register"]
