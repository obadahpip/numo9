"""Books for the K-05 dashboard tests: the historical payables fixture (K-03, ``ap_aging_helpers``:
chequing funded 10,000.00 on 2 January, bills paid in June and July) plus a **petty cash**
account (bank type ``cash``) topped up by a 200.00 transfer on 2 July and spent 80.00 on
supplies on 20 July. ``TODAY`` is 31 July 2026."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.banking.services import create_bank_account
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from tests.ap_aging_helpers import historical_payables

D = Decimal
TODAY = dt.date(2026, 7, 31)


def journal(books: dict[str, Any], day: dt.date, debit: Any, credit: Any, amount: str) -> Any:
    with org_context(books["org"]):
        return post_journal(
            JournalSpec(
                date=day,
                narration="Dashboard fixture",
                lines=(LineSpec(debit, debit=D(amount)), LineSpec(credit, credit=D(amount))),
            ),
            organisation=books["org"],
            user=books["owner"],
        )


def dashboard_books() -> dict[str, Any]:
    books = historical_payables()
    org = books["org"]
    books["petty"] = create_bank_account(org, type="cash", display_name="Petty cash")
    journal(
        books, dt.date(2026, 7, 2), books["petty"].gl_account, books["bank"].gl_account, "200.00"
    )
    journal(books, dt.date(2026, 7, 20), books["expense"], books["petty"].gl_account, "80.00")
    return books
