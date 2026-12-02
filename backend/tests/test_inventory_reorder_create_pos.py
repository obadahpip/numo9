"""H-07-T05 — "Create draft POs": one PO per supplier, lines from the suggestions, supplier price
/ last cost, through E-01.

Acceptance: suggestions of 3 suppliers → 3 draft POs, each with its lines (item, base unit,
suggested quantity, supplier last cost or the item's purchase price, purchase account and tax
code) and E-01 totals; a typed quantity and a chosen supplier win; an item without a supplier is
refused and nothing is created; the drafts then go through E-01 (submit / approve) and count as on
order, so the suggestion drops to zero."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.models import InventoryError, ReorderRule
from numo9.inventory.purchase_drafts import Pick, create_draft_pos
from numo9.inventory.suggestions import suggest
from numo9.purchases.approvals import approve
from numo9.purchases.models import PurchaseOrder
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.reorder_helpers import item, reorder_books, rule, stock, supplier

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = reorder_books()
    with org_context(books["org"]):
        books["third_supplier"] = contact(books["org"], "Laurentian Woods", roles=["supplier"])
    chair = item(books, "CH-100", "Oak dining chair", purchase_price=D("17"))
    supplier(books, chair, last_cost=D("18.50"))
    rule(books, chair, reorder_point=D(20), reorder_qty=D(48))
    table = item(books, "TB-200", "Maple table", purchase_price=D("64"))
    supplier(books, table, min_order_qty=D(12))
    stock(books, table, "3")
    rule(books, table, reorder_point=D(4), reorder_qty=D(30))
    stain = item(books, "PT-500", "Wood stain 500 mL", purchase_price=D("7.80"))
    supplier(books, stain, "other", last_cost=D("8.10"))
    rule(books, stain, reorder_point=D(12), reorder_qty=D(24))
    birch = item(books, "BR-1", "Birch board", purchase_price=D("4.25"))
    supplier(books, birch, "third_supplier", last_cost=D("9.99"), currency="USD")
    rule(books, birch, "store", reorder_point=D(5), reorder_qty=D(10))
    glue = item(books, "GL-100", "Wood glue", purchase_price=D("3"))
    rule(books, glue, reorder_point=D(10), reorder_qty=D(20))
    return books


def rules(books: dict[str, Any], *codes: str) -> list[ReorderRule]:
    with org_context(books["org"]):
        return [ReorderRule.objects.get(item__code=code) for code in codes]


def test_three_suppliers_give_three_draft_pos(books: dict[str, Any]) -> None:
    picks = [Pick(r) for r in rules(books, "CH-100", "TB-200", "PT-500", "BR-1")]
    orders = create_draft_pos(books["org"], books["buyer"], picks)
    assert [o.contact.display_name for o in orders] == [
        "Cedar Supply Co.",
        "Laurentian Woods",
        "Maple Hardware Ltd",
    ]
    with org_context(books["org"]):
        assert PurchaseOrder.objects.count() == 3
        cedar, laurentian, maple = (
            list(o.lines.select_related("item", "entered_unit").order_by("position"))
            for o in orders
        )
        assert all(o.status == "draft" and o.created_by == books["buyer"] for o in orders)
    assert [(ln.item.code, ln.quantity, ln.unit_price) for ln in cedar] == [
        ("CH-100", D(48), D("18.50")),
        ("TB-200", D(36), D("64")),  # no last cost → purchase price; 30 up to MOQ 12
    ]
    assert cedar[0].entered_unit.code == "ea" and cedar[0].base_qty == D(48)
    assert cedar[0].description == "Oak dining chair"
    # A USD last cost isn't the PO currency: the item's purchase price is used.
    assert [(ln.item.code, ln.unit_price) for ln in laurentian] == [("BR-1", D("4.25"))]
    assert [(ln.item.code, ln.quantity, ln.unit_price) for ln in maple] == [
        ("PT-500", D(24), D("8.10"))
    ]
    assert orders[0].subtotal == D("888.00") + D("2304.00")


def test_typed_quantity_and_chosen_supplier_win(books: dict[str, Any]) -> None:
    glue, chair = rules(books, "GL-100", "CH-100")
    (order,) = create_draft_pos(
        books["org"],
        books["owner"],
        [Pick(glue, supplier=books["other"]), Pick(chair, qty=D("10.2"), supplier=books["other"])],
    )
    assert order.contact == books["other"]
    with org_context(books["org"]):
        lines = list(order.lines.order_by("position").values_list("item__code", "quantity"))
    assert lines == [("GL-100", D(20)), ("CH-100", D(11))]


def test_no_supplier_is_refused_and_nothing_created(books: dict[str, Any]) -> None:
    with pytest.raises(InventoryError) as error:
        create_draft_pos(
            books["org"], books["owner"], [Pick(r) for r in rules(books, "CH-100", "GL-100")]
        )
    assert error.value.error_dict["supplier"][0].code == "inventory.reorder.no_supplier"
    assert "GL-100" in error.value.error_dict["supplier"][0].messages[0]
    with org_context(books["org"]):
        assert PurchaseOrder.objects.count() == 0
    with pytest.raises(InventoryError) as error:
        create_draft_pos(books["org"], books["owner"], [Pick(rules(books, "CH-100")[0], qty=D(0))])
    assert error.value.error_dict["qty"][0].code == "inventory.reorder.quantity"


def test_drafts_flow_through_e01_and_count_as_on_order(books: dict[str, Any]) -> None:
    (order,) = create_draft_pos(books["org"], books["owner"], rules_picks(books, "CH-100"))
    approve(order, books["owner"])
    chair = next(s for s in suggest(books["org"]) if s.item.code == "CH-100")
    assert (chair.on_order, chair.covered, chair.qty) == (D(48), True, D(0))


def rules_picks(books: dict[str, Any], *codes: str) -> list[Pick]:
    return [Pick(r) for r in rules(books, *codes)]
