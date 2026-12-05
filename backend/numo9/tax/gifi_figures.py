"""The tax-book figures a GIFI export reads (G-07-T04/T05).

``figures(organisation, year_end)`` — from the **tax book** (K-07: lines ``both`` + ``tax``,
posted and reversed entries; ``numo9.ledger.balances.posted_lines``) for the fiscal year that
contains ``year_end`` (``start`` = its first day, ``end`` = ``year_end``):

- balance-sheet accounts (asset, liability, equity): the balance on ``end``;
- income-statement accounts (revenue, expense): the movement ``start``…``end``;
- ``prior_pl`` — what revenue and expense accounts still hold from before ``start`` (years never
  rolled to retained earnings): it belongs to opening retained earnings;
- the year's own year-end roll (C-06-T04: journals of type Closing dated in the year, and their
  reversals) is left out, so the figures are the **pre-closing** trial balance whether or not the
  year has been closed: income-statement accounts keep the year's income, and retained earnings
  its opening balance.

Amounts are ``debit − credit`` (raw). Σ balance-sheet + Σ income statement + ``prior_pl`` = 0,
because the tax book balances (C-02-T06) and the left-out closing journals balance themselves.
``tax_trial_balance`` is the plain K-07 trial balance on ``end`` for the tie-out.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Case, DecimalField, F, Q, Sum, When
from django.db.models.functions import Coalesce

from numo9.ledger.balances import posted_lines
from numo9.ledger.models import Account, AccountType, Book, JournalCategory
from numo9.ledger.period_close import fiscal_year_of
from numo9.ledger.trial_balance import TrialBalance, trial_balance
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

ZERO = Decimal("0.00")
MONEY = DecimalField(max_digits=18, decimal_places=2)
#: Account types reported on Schedule 100 / Schedule 125.
BALANCE_SHEET_TYPES = frozenset({AccountType.ASSET, AccountType.LIABILITY, AccountType.EQUITY})
INCOME_TYPES = frozenset({AccountType.REVENUE, AccountType.EXPENSE})


@dataclass(frozen=True)
class Figures:
    start: dt.date
    end: dt.date
    amounts: dict[int, Decimal] = field(default_factory=dict)  # account id → debit − credit
    prior_pl: Decimal = ZERO
    accounts: dict[int, Account] = field(default_factory=dict)

    def amount(self, account_id: int) -> Decimal:
        return self.amounts.get(account_id, ZERO)


def year_of(organisation: Organisation, year_end: dt.date) -> tuple[dt.date, dt.date]:
    """The first day of the fiscal year containing ``year_end``, and ``year_end``."""
    with org_context(organisation):
        start, _end = fiscal_year_of(organisation, year_end)
    return start, year_end


def figures(organisation: Organisation, year_end: dt.date) -> Figures:
    """The tax-book figures of the year ending ``year_end`` (module docstring)."""
    start, end = year_of(organisation, year_end)
    closing = Q(entry__journal_type=JournalCategory.CLOSING) | Q(
        entry__reversal_of__journal_type=JournalCategory.CLOSING
    )
    net = F("debit") - F("credit")
    rows = (
        posted_lines(Book.TAX, date_to=end, organisation=organisation)
        .exclude(Q(date__gte=start) & closing)
        .values("account_id")
        .annotate(
            total=Coalesce(Sum(net, output_field=MONEY), ZERO, output_field=MONEY),
            current=Coalesce(
                Sum(Case(When(date__gte=start, then=net), default=ZERO, output_field=MONEY)),
                ZERO,
                output_field=MONEY,
            ),
        )
        .order_by("account_id")
    )
    found = {row["account_id"]: (row["total"], row["current"]) for row in rows}
    accounts = {
        account.pk: account
        for account in Account._base_manager.filter(organisation=organisation).only(
            "pk",
            "public_id",
            "code",
            "name_i18n",
            "type",
            "subtype",
            "parent_id",
            "gifi_id",
            "status",
            "deleted_at",
        )
    }
    amounts: dict[int, Decimal] = {}
    prior_pl = ZERO
    for account_id, (total, current) in found.items():
        account = accounts[account_id]
        if account.type in INCOME_TYPES:
            prior_pl += total - current
            value = current
        else:
            value = total
        if value:
            amounts[account_id] = value
    return Figures(start, end, amounts, prior_pl, accounts)


def tax_trial_balance(organisation: Organisation, as_of: dt.date) -> TrialBalance:
    """The K-07 tax-book trial balance on ``as_of`` (the tie-out's reference)."""
    with org_context(organisation):
        return trial_balance(Book.TAX, as_of)
