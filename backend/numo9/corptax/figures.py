"""What the corporate tax computation reads from the books (G-08-T05).

``ledger_figures(organisation, start, end)`` → ``LedgerFigures`` for the tax year:

- **accounting net income** and the **Schedule 1 additions and deductions by category** from
  K-07's reconciliation (``numo9.reports.book_reconciliation.schedule1``: accounting NI →
  categories → tax NI, read through the book-aware layer), each with the journals that cause it;
- **the computation's own provision is left out**: the provision journals G-08 posts to the
  accounting book (source ``corptax.provision``, and any reversal of one) would otherwise lower
  accounting NI and raise the "Provision for income taxes" add-back by the same amount — step 1 is
  net income *before* this computation's provision, and the add-back keeps only other income tax
  entries. A recompute after confirming therefore gives the same figures;
- **a CCA claim that isn't posted yet** (I-03 draft or reopened, with claims) is added as a
  deduction "Capital cost allowance (claim not posted)" (line 403) from the I-03 feed
  (``numo9.assets.cca_feed.schedule8_feed``) — once posted it is in the tax book and comes through
  Schedule 1 instead, so the total doesn't change; ``cca_feed_version`` is kept for staleness;
- ``tax_book_net_income`` (the tax book's income statement) and ``reconciled`` (Schedule 1's
  difference is 0.00) for the step's source panel.

Call inside or outside the organisation's context.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .steps import ZERO, Adjustment

#: ``source_type`` of the provision journals (G-08-T12).
PROVISION_SOURCE = "corptax.provision"
#: The Schedule 1 category of the provision lines (K-07-T04 seed, line 101).
PROVISION_CATEGORY = "income_tax_expense"


@dataclass(frozen=True)
class LedgerFigures:
    accounting_net_income: Decimal
    adjustments: tuple[Adjustment, ...]
    tax_book_net_income: Decimal
    reconciled: bool
    provision_excluded: Decimal
    cca_posted: bool
    cca_feed_version: int
    cca_claim_pending: Decimal


def provision_entry_ids(start: dt.date, end: dt.date) -> set[int]:
    """The provision journals of the period and their reversals (inside the org's context)."""
    from django.db.models import Q

    from numo9.ledger.models import JournalEntry

    return set(
        JournalEntry.objects.filter(date__gte=start, date__lte=end)
        .filter(Q(source_type=PROVISION_SOURCE) | Q(reversal_of__source_type=PROVISION_SOURCE))
        .values_list("pk", flat=True)
    )


def provision_effect(entry_ids: set[int], start: dt.date, end: dt.date) -> Decimal:
    """Σ debit − credit of the provision journals' P&L lines in the accounting book."""
    from django.db.models import F, Sum, Value
    from django.db.models.functions import Coalesce

    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import AccountType, Book

    if not entry_ids:
        return ZERO
    found = (
        posted_lines(Book.ACCOUNTING, date_from=start, date_to=end)
        .filter(
            entry_id__in=entry_ids, account__type__in=(AccountType.REVENUE, AccountType.EXPENSE)
        )
        .aggregate(net=Coalesce(Sum(F("debit") - F("credit")), Value(ZERO)))
    )
    return Decimal(found["net"])


def ledger_figures(organisation: Any, start: dt.date, end: dt.date, tax_year: int) -> LedgerFigures:
    """Steps 1–3's inputs from the books (module docstring)."""
    from numo9.assets.cca_feed import schedule8_feed
    from numo9.reports.book_reconciliation import schedule1

    with org_context(organisation):
        schedule = schedule1(organisation, date_from=start, date_to=end)
        own = provision_entry_ids(start, end)
        excluded = provision_effect(own, start, end)
    adjustments: list[Adjustment] = []
    for kind, lines in (("addition", schedule.additions), ("deduction", schedule.deductions)):
        for line in lines:
            amount = Decimal(line.amount)
            causes = [c for c in line.causes if c.entry.pk not in own]
            if line.key == PROVISION_CATEGORY and kind == "addition":
                amount -= excluded
            if amount == ZERO:
                continue
            adjustments.append(
                Adjustment(
                    key=line.key,
                    label=line.label,
                    schedule1_line=line.schedule1_line,
                    kind=kind,
                    amount=amount,
                    journals=tuple(cause.as_dict() for cause in causes),
                )
            )
    feed = schedule8_feed(organisation, tax_year)
    pending = ZERO if feed.posted else Decimal(feed.claim_total)
    if pending > ZERO:
        adjustments.append(
            Adjustment(
                key="cca_pending",
                label=_("Capital cost allowance (claim not posted)"),
                schedule1_line="403",
                kind="deduction",
                amount=pending,
                source="cca_pending",
            )
        )
    return LedgerFigures(
        accounting_net_income=Decimal(schedule.accounting_net_income) + excluded,
        adjustments=tuple(adjustments),
        tax_book_net_income=Decimal(schedule.tax_net_income),
        reconciled=schedule.difference == ZERO,
        provision_excluded=excluded,
        cca_posted=feed.posted,
        cca_feed_version=feed.feed_version,
        cca_claim_pending=pending,
    )


__all__ = ["PROVISION_CATEGORY", "PROVISION_SOURCE", "LedgerFigures", "ledger_figures"]
