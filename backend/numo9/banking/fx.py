"""Foreign currency on bank accounts (R-02-T05, T06).

``clearing_account(organisation, currency)`` — the **exchange clearing** account of a currency: a
bank account of type Clearing in that currency (created on first use, "USD exchange clearing").
A payment that moves money between currencies — a USD invoice paid into a CAD account, a USD
bill paid from one — passes through it in the same journal: the document side in USD, the bank
side in CAD, the clearing account debited and credited the same CAD (and USD) so it **nets to
zero** after every payment; the difference between what the bank received and what the
receivable was booked at is the realised exchange gain or loss.

``foreign_balance(bank, as_of=None)`` — a foreign-currency bank account's balance in its own
currency: the foreign amounts of its ledger lines in that currency (posted and reversed
entries, accounting book), beside the CAD ledger balance (``balances.ledger_balance``).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.utils.translation import gettext as _

from numo9.ledger.models import LOCKED_STATUSES, Book, JournalLine
from numo9.tenancy.context import org_context

from .models import BankAccount, BankAccountType

ZERO = Decimal("0.00")


def clearing_account(organisation: Any, currency: str) -> BankAccount:
    """The organisation's exchange clearing account for ``currency`` (module docstring)."""
    from .services import create_bank_account

    code = currency.upper()
    with org_context(organisation):
        found = (
            BankAccount.objects.filter(
                type=BankAccountType.CLEARING,
                currency=code,
                deleted_at__isnull=True,
                display_name__iendswith=str(_("exchange clearing")),
            )
            .order_by("pk")
            .first()
        )
        if found is not None:
            return found
        return create_bank_account(
            organisation,
            type=BankAccountType.CLEARING,
            display_name=_("%(currency)s exchange clearing") % {"currency": code},
            currency=code,
        )


def foreign_balance(bank: BankAccount, as_of: dt.date | None = None) -> Decimal:
    """The account's balance in its own currency (module docstring)."""
    with org_context(bank.organisation):
        lines = JournalLine.objects.filter(
            account_id=bank.gl_account_id,
            book__in=(Book.BOTH, Book.ACCOUNTING),
            entry__status__in=sorted(LOCKED_STATUSES),
            currency=bank.currency.upper(),
        )
        if as_of is not None:
            lines = lines.filter(entry__date__lte=as_of)
        total = lines.aggregate(total=Sum("foreign_amount"))["total"]
    return Decimal(total or 0).quantize(Decimal("0.01"))
