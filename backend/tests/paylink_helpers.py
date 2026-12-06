"""Books for the invoice-payment tests (P-02): an Ontario seller (the D-03 sales books) with its
owner, an operating chequing account, connected to Stripe (the fake gateway — active account and
the clearing / fee / payout mapping), and invoice 101 at 1,130.00 (10 × 100.00 + HST 13 %) that
``revise_to_1017`` turns into 101-1 at 1,017.00 (9 hours: 900.00 + HST 117.00)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from tests.payments_helpers import FakeConnectGateway

__all__ = ["DAY", "invoice_books", "revise_to"]

DAY = dt.date(2026, 6, 15)


def invoice_books(name: str = "Maple & Pine Supply Co.", lines: Any = None) -> dict[str, Any]:
    from numo9.banking.services import create_bank_account
    from numo9.payments.onboarding import apply_account, connect
    from numo9.sales.posting import approve
    from numo9.tenancy.context import org_context
    from tests.journal_helpers import people
    from tests.sales_helpers import draft, sales_books

    books = sales_books(name)
    books.update(people(books["org"]))
    org, owner = books["org"], books["owner"]
    books["bank"] = create_bank_account(
        org, type="chequing", display_name="Operating chequing", user=owner
    )
    gateway = connect(org, owner)
    apply_account(
        gateway, FakeConnectGateway.set_account("account_active", gateway.stripe_account_id)
    )
    books["gateway"] = gateway
    invoice = draft(books, lines or [("10", "100.00", "sales.ON.standard")])
    with org_context(org):
        invoice.due_date = DAY + dt.timedelta(days=30)
        invoice.save(update_fields=["due_date"])
    books["invoice"] = approve(invoice, owner)
    books["customer"] = books["invoice"].contact
    return books


def revise_to(
    books: dict[str, Any], quantity: str = "9", reason: str = "Nine hours, not ten"
) -> Any:
    """Revise the invoice's first line to ``quantity`` hours (default → 101-1 at 1,017.00)."""
    from numo9.sales.revise import revise
    from numo9.sales.revisions import build_revision
    from numo9.tenancy.context import org_context

    with org_context(books["org"]):
        books["invoice"].refresh_from_db()
        opened = build_revision(books["invoice"])
    opened.lines[0]["quantity"] = Decimal(quantity)
    opened.reason = reason
    revision = revise(books["invoice"], opened, books["owner"])
    with org_context(books["org"]):
        books["invoice"].refresh_from_db()
    return revision
