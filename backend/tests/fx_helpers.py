"""Foreign-currency books for the R-02 tests: the D-03a sales books (Ontario, template chart, HST)
with USD turned on, Bank of Canada rates on chosen days, a CAD chequing account and the E-02
purchase books with a USD supplier."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db.models import Sum

from numo9.banking.services import create_bank_account
from numo9.currencies.models import BANK_OF_CANADA, FeedRate, OrgCurrency
from numo9.ledger.models import JournalEntry, JournalLine
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import DAY, sales_books

D = Decimal
__all__ = ["DAY", "D", "enable", "fx_books", "ledger_lines", "rate", "role_balance"]


def enable(org: Any, code: str = "USD") -> None:
    with org_context(org):
        if not OrgCurrency.objects.filter(currency=code).exists():
            OrgCurrency(organisation=org, currency=code).save()


def rate(day: dt.date, value: str, currency: str = "USD") -> None:
    """The Bank of Canada rate of ``day``: one ``currency`` in CAD."""
    FeedRate.objects.update_or_create(
        provider=BANK_OF_CANADA, date=day, currency=currency, defaults={"rate": D(value)}
    )


def fx_books(name: str = "Maple Exports Inc.") -> dict[str, Any]:
    """Sales books with USD on, the ON customer billed in USD, an owner and a CAD chequing."""
    books = sales_books(name)
    org = books["org"]
    books.update(people(org))
    enable(org)
    customer = books["customers"]["ON"]
    with org_context(org):
        customer.currency = "USD"
        customer.save()
    books["customer"] = customer
    books["bank"] = create_bank_account(org, type="chequing", display_name="TD Chequing")
    return books


def ledger_lines(
    entry: JournalEntry | None, org: Any
) -> list[tuple[str, Decimal, Decimal, str | None, Decimal | None]]:
    """(account code, debit, credit, currency, foreign amount) of an entry, in line order."""
    assert entry is not None
    with org_context(org):
        return [
            (line.account.code, line.debit, line.credit, line.currency, line.foreign_amount)
            for line in JournalLine.objects.filter(entry=entry)
            .select_related("account")
            .order_by("line_no")
        ]


def role_balance(org: Any, role: str, contact: Any = None) -> tuple[Decimal, Decimal]:
    """(CAD balance, foreign balance) of the system-role account (optionally one contact)."""
    with org_context(org):
        rows = JournalLine.objects.filter(account__system_role=role)
        if contact is not None:
            rows = rows.filter(contact=contact)
        totals = rows.aggregate(
            debit=Sum("debit"), credit=Sum("credit"), foreign=Sum("foreign_amount")
        )
    return (
        D(totals["debit"] or 0) - D(totals["credit"] or 0),
        D(totals["foreign"] or 0),
    )
