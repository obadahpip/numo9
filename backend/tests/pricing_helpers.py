"""Books for the margins & pricing tests (H-12): the H-10 movement books (chair, table, lamp,
Main and the Montréal Store, a customer) with a second customer, a service, a category tree
(Dining › Chairs, Lighting) and builders for sales facts and variable cost rules.

The October fixture (``october_margins``) — worked by hand in the margin tests and in
``tests/fixtures/inventory/pricing/margins.yaml``:

- chair (Chairs ⊂ Dining): Oct 5 10 sold at Main to Lakeview (1,200.00 / COGS 600.00), Oct 20 5 at
  the store to Rideau (600.00 / 300.00), Oct 25 a credit note −1 at Main to Lakeview (−120.00 /
  −60.00);
- table (Dining): Oct 10 2 at Main to Lakeview (1,800.00 / 1,080.00);
- lamp (Lighting): Oct 12 10 at the store to Rideau (900.00 / 450.00);
- delivery (a service, no category): Oct 12 1 at Main to Lakeview (50.00, no COGS).

Rules: commissions 6 % of revenue (organisation, all year); payment processing 2.5 % of revenue
(organisation) to Oct 15 then 3 % from Oct 16; packaging 2.00 a unit for Dining, 3.00 for the chair
from Oct 15; freight-out 10 % of cost for Lighting.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from numo9.inventory.analytics_models import FactDocument, FactKind, SalesItemFact
from numo9.inventory.pricing_models import VariableCostRule
from numo9.items.models import ItemCategory
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.inventory_helpers import tracked_item
from tests.movement_helpers import movement_books

D = Decimal
JAN = dt.date(2026, 1, 1)


def oct_(day: int) -> dt.date:
    return dt.date(2026, 10, day)


def category(org: Any, name: str, parent: ItemCategory | None = None) -> ItemCategory:
    with org_context(org):
        made = ItemCategory(organisation=org, name=name, parent=parent)
        made.save()
        return made


def pricing_books(name: str = "Maple & Pine Supply Co.") -> dict[str, Any]:
    from numo9.items.models import Item

    books = movement_books(name)
    org = books["org"]
    books["rideau"] = contact(org, "Rideau Interiors", roles=["customer"])
    books["dining"] = category(org, "Dining")
    books["chairs"] = category(org, "Chairs", books["dining"])
    books["lighting"] = category(org, "Lighting")
    with org_context(org):
        books["delivery"] = Item(
            organisation=org, code="DLV", name="Local delivery", type="service",
            sales_price=D("50"),
        )  # fmt: skip
        books["delivery"].save()
        for key, cat in (("chair", "chairs"), ("table", "dining"), ("lamp", "lighting")):
            item = books[key]
            item.category = books[cat]
            item.save()
    return books


def fact(
    books: dict[str, Any],
    item: str,
    when: dt.date,
    qty: str,
    revenue: str,
    cogs: str,
    *,
    where: str | None = "main",
    customer: str = "customer",
    kind: str = FactKind.INVOICE,
) -> SalesItemFact:
    org = books["org"]
    note = kind == FactKind.CREDIT_NOTE
    made_item = books[item]
    with org_context(org):
        made = SalesItemFact(
            organisation=org,
            date=when,
            kind=kind,
            item=made_item,
            location=books[where] if where else None,
            customer=books[customer],
            category_id=made_item.category_id,
            item_type=made_item.type,
            qty_base=D(qty),
            revenue_base=D(revenue),
            cogs_base=D(cogs),
            document_type=FactDocument.CREDIT_NOTE if note else FactDocument.INVOICE,
            document_id=uuid.uuid4(),
            line_id=uuid.uuid4(),
            document_number="CN-1" if note else "INV-1",
        )
        made.save()
        return made


def cost_rule(books: dict[str, Any], **fields: Any) -> VariableCostRule:
    values: dict[str, Any] = {
        "organisation": books["org"],
        "scope": "organisation",
        "effective_from": JAN,
        "created_by": books["owner"],
    }
    for key in ("item", "category"):
        if isinstance(fields.get(key), str):
            fields[key] = books[fields[key]]
    values.update(fields)
    with org_context(books["org"]):
        made = VariableCostRule(**values)
        made.save()
        return made


def october_margins(name: str = "Maple & Pine Supply Co.") -> dict[str, Any]:
    books = pricing_books(name)
    fact(books, "chair", oct_(5), "10", "1200.00", "600.00")
    fact(books, "chair", oct_(20), "5", "600.00", "300.00", where="store", customer="rideau")
    fact(books, "chair", oct_(25), "-1", "-120.00", "-60.00", kind=FactKind.CREDIT_NOTE)
    fact(books, "table", oct_(10), "2", "1800.00", "1080.00")
    fact(books, "lamp", oct_(12), "10", "900.00", "450.00", where="store", customer="rideau")
    fact(books, "delivery", oct_(12), "1", "50.00", "0.00", where=None)
    cost_rule(books, kind="commission", basis="pct_revenue", value=D("6"))
    cost_rule(
        books, kind="payment_processing", basis="pct_revenue", value=D("2.5"),
        effective_to=oct_(15),
    )  # fmt: skip
    cost_rule(
        books, kind="payment_processing", basis="pct_revenue", value=D("3"),
        effective_from=oct_(16),
    )  # fmt: skip
    cost_rule(
        books, scope="category", category="dining", kind="packaging", basis="amount", value=D("2")
    )
    cost_rule(
        books, scope="item", item="chair", kind="packaging", basis="amount", value=D("3"),
        effective_from=oct_(15),
    )  # fmt: skip
    cost_rule(
        books, scope="category", category="lighting", kind="freight_out", basis="pct_cost",
        value=D("10"),
    )  # fmt: skip
    return books


def retail_list(books: dict[str, Any], prices: dict[str, str], **fields: Any) -> Any:
    """The default "Retail" list (CAD) with quantity-1 prices open from the start."""
    from numo9.items.models import PriceList, PriceListItem

    org = books["org"]
    with org_context(org):
        made = PriceList(organisation=org, name=fields.pop("name", "Retail"), **fields)
        if "is_default" not in fields:
            made.is_default = True
        made.save()
        for key, price in prices.items():
            PriceListItem(organisation=org, price_list=made, item=books[key], price=D(price)).save()
    return made


def scenario_books() -> dict[str, Any]:
    """The October margins with a Retail list (chair 120, table 900, lamp 90, set 1,800 — the
    delivery service has no list price: its base price 50 applies) and an oak dining set never
    sold, 2 received at 900.00 (its landed unit cost)."""
    from numo9.inventory.models import MovementType
    from tests.movement_helpers import move

    books = october_margins()
    books["set"] = tracked_item(books["org"], "SET-5", name="Oak dining set")
    move(books, dt.date(2026, 9, 1), ("set", "main", "2", MovementType.RECEIPT), cost="900.00")
    books["retail"] = retail_list(
        books, {"chair": "120.00", "table": "900.00", "lamp": "90.00", "set": "1800.00"}
    )
    return books
