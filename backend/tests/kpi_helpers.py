"""Books for the management-KPI tests (H-13): the H-10 October stock books (chair at Main, lamp at
the Montréal store — sales facts and stock movements with their COGS journals) plus revenue and
expense journals on accounts made for the tests, and the cost-account mapping."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.kpis.models import KpiCostAccount
from numo9.ledger.services import post_journal
from numo9.tenancy.context import org_context
from tests.journal_helpers import pay
from tests.ledger_helpers import account
from tests.movement_helpers import october_books

D = Decimal
OCT = (dt.date(2026, 10, 1), dt.date(2026, 10, 31))


def kpi_books() -> dict[str, Any]:
    """October books with: revenue 1,000.00 (Oct 15); rent 300.00 on 6906 (child of 6905
    Premises, Oct 3) and 999.00 in September; insurance 120.00 (6907, Oct 10); amortization
    50.00 (6908, Oct 31); freight out 40.00 (6909, Oct 12). Nothing is mapped."""
    books = october_books()
    org = books["org"]
    with org_context(org):
        books["ar"] = account(org, "1905", "Trade receivable (tests)", subtype="current_asset")
        books["sales"] = account(org, "4905", "Sales (tests)", subtype="revenue")
        books["premises"] = account(org, "6905", "Premises")
        books["rent"] = account(org, "6906", "Rent — Main", parent=books["premises"])
        books["insurance"] = account(org, "6907", "Insurance")
        books["amortisation"] = account(org, "6908", "Amortization (tests)", subtype="amortisation")
        books["freight"] = account(org, "6909", "Freight out")
        for debit, credit, amount, day in (
            ("ar", "sales", "1000.00", dt.date(2026, 10, 15)),
            ("rent", "ar", "300.00", dt.date(2026, 10, 3)),
            ("rent", "ar", "999.00", dt.date(2026, 9, 3)),
            ("insurance", "ar", "120.00", dt.date(2026, 10, 10)),
            ("amortisation", "ar", "50.00", dt.date(2026, 10, 31)),
            ("freight", "ar", "40.00", dt.date(2026, 10, 12)),
        ):
            post_journal(pay(books[debit], books[credit], amount, day), user=None)
    return books


def map_cost(
    books: dict[str, Any], kind: str, *, account: str | None = None, subtype: str = ""
) -> KpiCostAccount:
    org = books["org"]
    with org_context(org):
        row = KpiCostAccount(
            organisation=org,
            kind=kind,
            account=books[account] if account else None,
            subtype=subtype,
        )
        row.save()
        return row
