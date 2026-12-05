"""The adjusted trial balance query (K-10-T03): trial balance + draft adjustments per account.

``adjusted_trial_balance(book, date_from, date_to)`` — for the active organisation (or
``organisation=``), every account of ``book`` (accounting or tax, ``numo9.ledger.balances``):

- **opening** — the account's net balance (debit − credit) of posted lines dated before
  ``date_from``;
- **debits / credits** — the posted lines dated ``date_from`` … ``date_to``;
- **closing** = opening + debits − credits (the trial balance on ``date_to``);
- **adjustment debit / credit** — the lines of the organisation's **draft** proposed
  adjustments (K-10-T02) dated on or before ``date_to`` whose book belongs to ``book``: an
  adjustment in *both* books shows in each, an *accounting* or *tax* one only in its own book.
  Posted adjustments are in the ledger (their journals are in debits / credits) and discarded
  ones count nowhere, so nothing is counted twice; a draft whose journal is awaiting approval is
  still a proposal (its journal isn't in the ledger yet);
- **adjusted** = closing + adjustment debit − adjustment credit — on every row, by construction.

Rows are sorted by account code (gap #57); an account shows when it has an opening balance, a
movement or an adjustment line (accounts with nothing in the period are left out). Each row
names the adjustments that touch it (the screen's AJE chips). Totals:
Σ closing = 0 (every posted entry balances in each book, C-02-T06) and Σ adjusted = Σ adjustment
(= 0 when every included adjustment balances — ``balanced``).
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from numo9.ledger.balances import balances, line_books, totals
from numo9.ledger.models import Account, JournalStatus
from numo9.tenancy.context import current_org

from .models import AdjustmentStatus, ProposedAdjustment, ProposedAdjustmentLine

ZERO = Decimal("0.00")


def debit_part(net: Decimal) -> Decimal:
    """The debit column of a signed balance (positive = debit)."""
    return net if net > 0 else ZERO


def credit_part(net: Decimal) -> Decimal:
    return -net if net < 0 else ZERO


@dataclass(frozen=True)
class AdjustmentRef:
    public_id: str
    number: int

    @property
    def label(self) -> str:
        return f"AJE-{self.number}"


@dataclass(frozen=True)
class AdjustedRow:
    account_id: int
    code: str
    name: str
    type: str
    opening: Decimal
    debit: Decimal
    credit: Decimal
    adjustment_debit: Decimal = ZERO
    adjustment_credit: Decimal = ZERO
    adjustments: tuple[AdjustmentRef, ...] = ()

    @property
    def closing(self) -> Decimal:
        return self.opening + self.debit - self.credit

    @property
    def adjustment(self) -> Decimal:
        return self.adjustment_debit - self.adjustment_credit

    @property
    def adjusted(self) -> Decimal:
        return self.closing + self.adjustment

    def values(self) -> list[Decimal]:
        """The ten report columns: opening, movement, closing, adjustment, adjusted — each as a
        debit / credit pair."""
        return [
            debit_part(self.opening),
            credit_part(self.opening),
            self.debit,
            self.credit,
            debit_part(self.closing),
            credit_part(self.closing),
            self.adjustment_debit,
            self.adjustment_credit,
            debit_part(self.adjusted),
            credit_part(self.adjusted),
        ]


@dataclass(frozen=True)
class AdjustedTrialBalance:
    book: str
    date_from: dt.date
    date_to: dt.date
    rows: tuple[AdjustedRow, ...] = field(default_factory=tuple)
    #: The draft adjustments included, in number order.
    adjustments: tuple[AdjustmentRef, ...] = ()

    def column_totals(self) -> list[Decimal]:
        sums = [ZERO] * 10
        for row in self.rows:
            sums = [a + b for a, b in zip(sums, row.values(), strict=True)]
        return sums

    @property
    def total_closing(self) -> Decimal:
        return sum((row.closing for row in self.rows), ZERO)

    @property
    def total_adjustment(self) -> Decimal:
        return sum((row.adjustment for row in self.rows), ZERO)

    @property
    def total_adjusted(self) -> Decimal:
        return sum((row.adjusted for row in self.rows), ZERO)

    @property
    def balanced(self) -> bool:
        return self.total_closing == ZERO and self.total_adjusted == ZERO


def draft_adjustments(
    book: str, date_to: dt.date, *, organisation: Any
) -> list[ProposedAdjustment]:
    """The draft adjustments that count in ``book`` up to ``date_to`` (module docstring)."""
    return list(
        ProposedAdjustment._base_manager.filter(
            organisation=organisation,
            deleted_at__isnull=True,
            status=AdjustmentStatus.DRAFT,
            book__in=line_books(book),
            date__lte=date_to,
        )
        .exclude(journal__status__in=[JournalStatus.POSTED, JournalStatus.REVERSED])
        .order_by("number")
    )


def adjusted_trial_balance(
    book: str,
    date_from: dt.date,
    date_to: dt.date,
    *,
    organisation: Any = None,
) -> AdjustedTrialBalance:
    """The adjusted trial balance of ``book`` for ``date_from`` … ``date_to`` (module docstring)."""
    organisation = organisation or current_org()
    if organisation is None:
        raise ValueError("An adjusted trial balance needs an active organisation.")
    line_books(book)  # accounting or tax only
    if date_from > date_to:
        raise ValueError("The period ends before it starts.")
    opening = balances(book, as_of=date_from - dt.timedelta(days=1), organisation=organisation)
    moves = totals(book, date_from=date_from, as_of=date_to, organisation=organisation)
    included = draft_adjustments(book, date_to, organisation=organisation)
    refs = {item.pk: AdjustmentRef(str(item.public_id), item.number) for item in included}
    adj: dict[int, list[Decimal]] = defaultdict(lambda: [ZERO, ZERO])
    touching: dict[int, list[AdjustmentRef]] = defaultdict(list)
    lines = ProposedAdjustmentLine._base_manager.filter(
        organisation=organisation, adjustment_id__in=list(refs)
    ).order_by("adjustment__number", "line_no")
    for line in lines:
        sums = adj[line.account_id]
        sums[0] += line.debit
        sums[1] += line.credit
        ref = refs[line.adjustment_id]
        if ref not in touching[line.account_id]:
            touching[line.account_id].append(ref)
    ids = set(opening) | set(moves) | set(adj)
    accounts = Account._base_manager.filter(organisation=organisation, pk__in=list(ids)).only(
        "pk", "code", "name_i18n", "type"
    )
    rows = []
    for account in sorted(accounts, key=lambda item: (item.code.casefold(), item.pk)):
        debit, credit = moves.get(account.pk, (ZERO, ZERO))
        adj_debit, adj_credit = adj.get(account.pk, [ZERO, ZERO])
        row = AdjustedRow(
            account.pk,
            account.code,
            account.name,
            account.type,
            opening.get(account.pk, ZERO),
            debit,
            credit,
            adj_debit,
            adj_credit,
            tuple(touching.get(account.pk, ())),
        )
        rows.append(row)
    return AdjustedTrialBalance(book, date_from, date_to, tuple(rows), tuple(refs.values()))
