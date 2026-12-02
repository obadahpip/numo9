"""Books for the reorder tests (H-07): the E-01 purchase books (Ontario chart, suppliers Cedar
Supply Co. and Maple Hardware Ltd, an owner with a PO approval limit) with tracked items, their
preferred suppliers, stock at the default location and reorder rules."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from numo9.inventory.locations import default_location
from numo9.inventory.models import ReorderRule
from numo9.inventory.stock import StockLevelService
from numo9.items.models import ItemSupplier
from numo9.tenancy.context import org_context
from tests.inventory_helpers import location, tracked_item
from tests.purchase_helpers import purchase_books

D = Decimal


def reorder_books() -> dict[str, Any]:
    books = purchase_books()
    org = books["org"]
    with org_context(org):
        books["main"] = default_location(org)
    books["store"] = location(org, "MTL", "Montréal Store")
    books["third"] = location(org, "CGY", "Calgary Depot")
    return books


def item(books: dict[str, Any], code: str, name: str, **fields: Any) -> Any:
    made = tracked_item(books["org"], code, name=name, **fields)
    books[code] = made
    return made


def supplier(
    books: dict[str, Any], made: Any, who: str = "supplier", **fields: Any
) -> ItemSupplier:
    values: dict[str, Any] = {"preferred": True, "currency": "CAD", **fields}
    with org_context(books["org"]):
        link = ItemSupplier(organisation=books["org"], item=made, supplier=books[who], **values)
        link.save()
        return link


def stock(books: dict[str, Any], made: Any, qty: str, where: str = "main") -> None:
    with org_context(books["org"]):
        StockLevelService.apply(D(qty), made, books[where])


def rule(books: dict[str, Any], made: Any, where: str = "main", **fields: Any) -> ReorderRule:
    with org_context(books["org"]):
        found = ReorderRule(organisation=books["org"], item=made, location=books[where], **fields)
        found.save()
        return found
