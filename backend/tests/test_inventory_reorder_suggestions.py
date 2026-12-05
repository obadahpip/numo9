"""H-07-T04 — suggestion service: qty = max(reorder qty or EOQ, max level − (on hand + on order)),
grouped by preferred supplier, MOQ rounding.

Fixture (the expected column is the acceptance table):

| item | where | on hand | on order | point | reorder qty | max | supplier (MOQ) | expected |
|---|---|---|---|---|---|---|---|---|
| CH-100 | Main | 12 | 6 | 20 | 48 | 120 | Cedar | 102 = 120 − (12 + 6) |
| TB-200 | Main | 3 | 0 | 4 | 30 | — | Cedar (12) | 36 (30 up to a multiple of 12) |
| PT-500 | Main | 2 | 0 | 12 | 24, use EOQ | — | Maple | 24 (EOQ withheld → reorder qty) |
| VN-100 | Main | 1 | 4 | 4 | 6 | — | Maple | 0 — covered by the open PO |
| GL-100 | Montréal | 0 | — | 10 | 20 | — | none | 20, "Choose supplier" |
| SH-010 | Main | 50 | 0 | 10 | 100 | — | Cedar | not listed (healthy) |
| ZP-001 | Main | 0 | 0 | 0 | 5 | — | Cedar | never (point 0) |
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.suggestions import grouped, round_up, set_eoq_provider, suggest
from numo9.items.models import Unit
from numo9.purchases.approvals import approve
from numo9.purchases.models import PurchaseOrderLine
from numo9.tenancy.context import org_context
from tests.purchase_helpers import po
from tests.reorder_helpers import item, reorder_books, rule, stock, supplier

pytestmark = pytest.mark.django_db
D = Decimal


def open_po(books: dict[str, Any], made: Any, ordered: str, received: str, who: str) -> None:
    order = po(books, [(ordered, "1.00")], supplier=who)
    with org_context(books["org"]):
        line = order.lines.get()
        line.item = made
        line.save()
    approve(order, books["owner"])
    with org_context(books["org"]):
        PurchaseOrderLine.objects.filter(pk=line.pk).update(quantity_received=D(received))


@pytest.fixture
def books() -> dict[str, Any]:
    books = reorder_books()
    chair = item(books, "CH-100", "Oak dining chair", purchase_price=D("17"))
    supplier(books, chair, last_cost=D("18.50"))
    stock(books, chair, "12")
    rule(books, chair, reorder_point=D(20), reorder_qty=D(48), max_level=D(120))
    open_po(books, chair, "10", "4", "supplier")  # 6 on order
    table = item(books, "TB-200", "Maple table", purchase_price=D("64"))
    supplier(books, table, min_order_qty=D(12), last_cost=D("64.00"))
    stock(books, table, "3")
    rule(books, table, reorder_point=D(4), reorder_qty=D(30))
    stain = item(books, "PT-500", "Wood stain 500 mL", purchase_price=D("7.80"))
    supplier(books, stain, "other")
    stock(books, stain, "2")
    rule(books, stain, reorder_point=D(12), reorder_qty=D(24), use_eoq=True)
    varnish = item(books, "VN-100", "Varnish 1 L", purchase_price=D("12"))
    supplier(books, varnish, "other")
    stock(books, varnish, "1")
    rule(books, varnish, reorder_point=D(4), reorder_qty=D(6))
    open_po(books, varnish, "4", "0", "other")  # 4 on order: 1 + 4 ≥ 4
    glue = item(books, "GL-100", "Wood glue", purchase_price=D("3"))
    rule(books, glue, "store", reorder_point=D(10), reorder_qty=D(20))
    shelf = item(books, "SH-010", "Shelf bracket")
    supplier(books, shelf)
    stock(books, shelf, "50")
    rule(books, shelf, reorder_point=D(10), reorder_qty=D(100))
    zero = item(books, "ZP-001", "Zero point")
    rule(books, zero, reorder_point=D(0), reorder_qty=D(5))
    return books


def test_fixture_suggestions_match_expected(books: dict[str, Any]) -> None:
    found = {(s.item.code, s.location.code): s for s in suggest(books["org"])}
    assert set(found) == {
        ("CH-100", "MAIN"),
        ("TB-200", "MAIN"),
        ("PT-500", "MAIN"),
        ("VN-100", "MAIN"),
        ("GL-100", "MTL"),
    }
    chair = found[("CH-100", "MAIN")]
    assert (chair.on_hand, chair.on_order, chair.base_qty, chair.qty) == (
        D(12),
        D(6),
        D(102),
        D(102),
    )
    assert chair.unit_cost == D("18.50") and chair.amount == D("1887.00")
    table = found[("TB-200", "MAIN")]
    assert (table.moq, table.base_qty, table.qty) == (D(12), D(30), D(36))
    stain = found[("PT-500", "MAIN")]
    # H-11 installed the EOQ engine: no demand → the EOQ is withheld (explained), reorder qty used.
    assert (stain.eoq_status, stain.eoq, stain.qty) == ("withheld", None, D(24))
    assert "No demand for PT-500" in stain.eoq_message
    assert stain.unit_cost == D("7.80")  # no supplier last cost → the item's purchase price
    varnish = found[("VN-100", "MAIN")]
    assert (varnish.on_order, varnish.covered, varnish.qty) == (D(4), True, D(0))
    glue = found[("GL-100", "MTL")]
    assert (glue.supplier, glue.qty, glue.on_order) == (None, D(20), D(0))


def test_grouped_by_preferred_supplier_no_supplier_last(books: dict[str, Any]) -> None:
    groups = grouped(suggest(books["org"]))
    assert [(g.supplier.display_name if g.supplier else None) for g in groups] == [
        "Cedar Supply Co.",
        "Maple Hardware Ltd",
        None,
    ]
    assert [s.item.code for s in groups[0].suggestions] == ["CH-100", "TB-200"]
    assert groups[0].total == D("1887.00") + D("2304.00")


def test_include_all_lists_healthy_rules_never_point_zero(books: dict[str, Any]) -> None:
    every = {s.item.code: s for s in suggest(books["org"], include_all=True)}
    assert "SH-010" in every and not every["SH-010"].below and "ZP-001" not in every
    only_store = suggest(books["org"], location=books["store"])
    assert [s.item.code for s in only_store] == ["GL-100"]


def test_eoq_provider_replaces_the_reorder_qty(books: dict[str, Any]) -> None:
    previous = set_eoq_provider(lambda rule: D("37.2"))
    try:
        stain = next(s for s in suggest(books["org"]) if s.item.code == "PT-500")
    finally:
        set_eoq_provider(previous)
    assert (stain.eoq_status, stain.eoq, stain.qty) == ("used", D("37.2"), D(38))


def test_round_up_by_unit_and_moq(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        kg = Unit.objects.get(code="kg")
    resin = item(books, "RS-1", "Resin", base_unit=kg, quantity_precision=2)
    assert round_up(D("3.141"), resin, None) == D("3.15")
    assert round_up(D("3.141"), resin, D("0.5")) == D("3.5")
    assert round_up(D("2.2"), books["CH-100"], None) == D(3)
    assert round_up(D(0), books["CH-100"], D(12)) == D(0)
