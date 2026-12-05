"""Shared helpers for the proposed-adjustment / adjusted trial balance tests (K-10)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.adjustments.models import ProposedAdjustment, ProposedAdjustmentLine
from numo9.ledger.models import Account
from numo9.ledger.services import post_journal
from numo9.tenancy.models import Organisation
from tests.journal_helpers import pay
from tests.ledger_helpers import account

YEAR_END = dt.date(2026, 12, 31)


def chart(org: Organisation) -> dict[str, Account]:
    """Petty Cash 1000, Prepaid 1400, Due to shareholder 2400, Advertising 5515, Business fees
    5590, Travel 5920 — the teardown books' accounts (call inside the organisation's context)."""
    return {
        "petty": account(org, "1000", "Petty Cash", subtype="bank"),
        "prepaid": account(org, "1400", "Prepaid expenses", subtype="current_asset"),
        "shareholder": account(org, "2400", "Due to shareholder", subtype="current_liability"),
        "advertising": account(org, "5515", "Advertising & Promotions"),
        "fees": account(org, "5590", "Business Fees & Licenses"),
        "travel": account(org, "5920", "Travel"),
    }


def teardown_postings(accounts: dict[str, Account]) -> None:
    """Petty Cash credited 417.22 (advertising 117.22 + fees 300.00) on 3 Jun and 576.95 (travel)
    on 15 Jun 2026: Petty Cash −994.17."""
    post_journal(pay(accounts["advertising"], accounts["petty"], "117.22", dt.date(2026, 6, 3)))
    post_journal(pay(accounts["fees"], accounts["petty"], "300.00", dt.date(2026, 6, 3)))
    post_journal(pay(accounts["travel"], accounts["petty"], "576.95", dt.date(2026, 6, 15)))


def make_adjustment(
    org: Organisation,
    lines: list[tuple[Account, str, str]],
    *,
    date: dt.date = YEAR_END,
    description: str = "Adjustment",
    book: str = "both",
    journal_type: str = "adjusting",
    user: Any = None,
    tax_categories: dict[int, Any] | None = None,
) -> ProposedAdjustment:
    """A draft adjustment written straight to the tables (no validation): ``lines`` are
    ``(account, debit, credit)`` with amounts as strings ("" = 0)."""
    item: ProposedAdjustment = ProposedAdjustment.objects.create(
        organisation=org,
        number=ProposedAdjustment.next_number(org),
        date=date,
        description=description,
        book=book,
        journal_type=journal_type,
        created_by=user,
    )
    for no, (acct, debit, credit) in enumerate(lines, start=1):
        ProposedAdjustmentLine.objects.create(
            organisation=org,
            adjustment=item,
            line_no=no,
            account=acct,
            debit=Decimal(debit or "0"),
            credit=Decimal(credit or "0"),
            tax_category=(tax_categories or {}).get(no),
        )
    return item
