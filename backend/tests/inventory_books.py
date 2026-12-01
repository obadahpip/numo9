"""Books for the stock movement tests (H-04): an Ontario chart, an owner, the default location,
tracked items costed at 5.00, the GRNI and COGS accounts."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from numo9.inventory.accounts import cogs_account, grni_account, inventory_account
from numo9.inventory.locations import default_location
from numo9.ledger.models import JournalLine
from numo9.ledger.template import load_template
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import location, tracked_item
from tests.journal_helpers import people


def stock_books(name: str = "Maple & Pine Supply Co.") -> dict[str, Any]:
    org = Organisation.objects.create(name=name)
    with org_context(org):
        load_template(org, "ON")
    who = people(org)
    chair = tracked_item(org, purchase_price=Decimal("5"), sales_price=Decimal("20"))
    with org_context(org):
        return {
            "org": org,
            "owner": who["owner"],
            "chair": chair,
            "main": default_location(org),
            "store": location(org, "MTL", "Montréal Store"),
            "inventory": inventory_account(chair),
            "cogs": cogs_account(chair),
            "grni": grni_account(org),
        }


def balance(account: Any, entry: Any = None) -> Decimal:
    """Debits − credits posted to ``account`` (in one entry, or every posted entry)."""
    rows = JournalLine._base_manager.filter(account_id=account.pk)
    if entry is not None:
        rows = rows.filter(entry_id=entry.pk)
    total = Decimal(0)
    for debit, credit in rows.values_list("debit", "credit"):
        total += Decimal(debit) - Decimal(credit)
    return total
