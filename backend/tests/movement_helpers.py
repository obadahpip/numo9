"""Books for the stock-movement analysis tests (H-10): the H-04 stock books (Ontario chart, an
owner, Main and Montréal Store, chair costed at 5.00) with a table and a lamp, a customer, and
builders for stock movements (through the movement service) and sales facts (written directly:
the facts are derived data whose builder H-09 proved; the analysis reads them as they are)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from numo9.inventory.analytics_models import FactDocument, FactKind, SalesItemFact
from numo9.inventory.models import MovementType
from numo9.inventory.movements import MovementLine, MovementService
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.inventory_books import stock_books
from tests.inventory_helpers import tracked_item

D = Decimal
RECEIPTS = (MovementType.RECEIPT, MovementType.TRANSFER_IN, MovementType.ASSEMBLY_RECEIPT)


def movement_books(name: str = "Maple & Pine Supply Co.") -> dict[str, Any]:
    books = stock_books(name)
    org = books["org"]
    books["table"] = tracked_item(org, "TB-200", name="Oak table")
    books["lamp"] = tracked_item(org, "LMP-30", name="Brass floor lamp")
    books["customer"] = contact(org, "Lakeview Hotel", roles=["customer"])
    return books


def move(
    books: dict[str, Any], when: dt.date, *lines: tuple[str, str, str, str], cost: str = "5.00"
) -> None:
    """Lines of (item key, location key, quantity, movement type) in one movement-service call;
    receipts at ``cost``, everything else at the costing's cost."""
    built = []
    for item, where, qty, kind in lines:
        built.append(
            MovementLine(
                books[item],
                books[where],
                D(qty),
                kind,
                unit_cost=D(cost) if kind == MovementType.RECEIPT else None,
                contra_account=books["grni"] if kind in RECEIPTS else books["cogs"],
            )
        )
    with org_context(books["org"]):
        MovementService.record(
            built,
            date=when,
            source_type="tests.movement",
            source_id=uuid.uuid4().hex[:12],
            user=books["owner"],
        )


def sale(
    books: dict[str, Any],
    item: str,
    when: dt.date,
    qty: str,
    *,
    where: str | None = "main",
    revenue: str | None = None,
    cogs: str | None = None,
    kind: str = FactKind.INVOICE,
) -> SalesItemFact:
    """A sales fact row: quantity sold (negative for a credit note), revenue 20.00 a unit and
    COGS 5.00 a unit unless given; ``where=None`` for a credit note without a return."""
    org = books["org"]
    quantity = D(qty)
    note = kind == FactKind.CREDIT_NOTE
    with org_context(org):
        made = SalesItemFact(
            organisation=org,
            date=when,
            kind=kind,
            item=books[item],
            location=books[where] if where else None,
            customer=books["customer"],
            item_type=books[item].type,
            qty_base=quantity,
            revenue_base=D(revenue) if revenue is not None else quantity * 20,
            cogs_base=D(cogs) if cogs is not None else quantity * 5,
            document_type=FactDocument.CREDIT_NOTE if note else FactDocument.INVOICE,
            document_id=uuid.uuid4(),
            line_id=uuid.uuid4(),
            document_number="CN-1" if note else "INV-1",
        )
        made.save()
        return made


def sell(books: dict[str, Any], item: str, where: str, when: dt.date, qty: str) -> None:
    """A sale the way an approved invoice records it: the issue movement and the fact."""
    move(books, when, (item, where, f"-{qty}", MovementType.ISSUE))
    sale(books, item, when, qty, where=where)
