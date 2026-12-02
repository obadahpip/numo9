"""H-08-T04 — cost roll-up (current costs × qty × (1 + scrap)) and max-buildable with the
limiting component.

Fixture: SET-5 = 1 TB-200 @ 212.40 + 4 CH-100 @ 57.95 + 1 HW-12 @ 3.10 with 5 % scrap + 0.25 GL-1
@ 11.20 with 2 % scrap, labour 25.00 per set: one set rolls up to 450.32 + 25.00 = 475.32 (the
T01 wireframe), ten to 4,503.11 + 250.00. Max-buildable at Main with 9 tables, 26 chairs, 3 kits
and 96 glue: 2, limited by HW-12; with HW-12 back-ordered: 6, limited by CH-100."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.assemblies import BomLineInput
from numo9.inventory.assembly_rollup import max_buildable, needed, roll_up
from numo9.items.models import Item, TrackingMode
from numo9.tenancy.context import org_context
from tests.assembly_helpers import DAY, assembly_books, dining_set_bom, receive, stock_dining_set

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = assembly_books()
    stock_dining_set(books)
    return books


def labour_bom(books: dict[str, Any]) -> Any:
    return dining_set_bom(books, labour_cost=D("25"), absorption_account=books["cogs"])


def test_roll_up_of_one_set_matches_the_fixture(books: dict[str, Any]) -> None:
    bom = labour_bom(books)
    with org_context(books["org"]):
        result = roll_up(bom, books["main"], 1, DAY)
    assert [(r.line.component.code, r.needed, r.unit_cost, r.cost) for r in result.lines] == [
        ("TB-200", D("1"), D("212.40"), D("212.40")),
        ("CH-100", D("4"), D("57.95"), D("231.80")),
        ("HW-12", D("1.05"), D("3.10"), D("3.26")),
        ("GL-1", D("0.255"), D("11.20"), D("2.86")),
    ]
    assert (result.components, result.labour, result.total) == (
        D("450.32"),
        D("25.00"),
        D("475.32"),
    )
    assert result.unit_cost == D("475.32")


def test_roll_up_of_ten_sets(books: dict[str, Any]) -> None:
    bom = labour_bom(books)
    with org_context(books["org"]):
        result = roll_up(bom, books["main"], 10, DAY)
    assert [r.needed for r in result.lines] == [D("10"), D("40"), D("10.5"), D("2.55")]
    assert [r.cost for r in result.lines] == [D("2124.00"), D("2318.00"), D("32.55"), D("28.56")]
    assert (result.components, result.total, result.unit_cost) == (
        D("4503.11"),
        D("4753.11"),
        D("475.311"),
    )


def test_roll_up_follows_the_current_average_cost(books: dict[str, Any]) -> None:
    receive(books, "chair", "26", "62.05")  # average (57.95 + 62.05) / 2 = 60.00
    bom = dining_set_bom(books)
    with org_context(books["org"]):
        chairs = roll_up(bom, books["main"], 1, DAY).lines[1]
    assert (chairs.unit_cost, chairs.cost) == (D("60.000000"), D("240.00"))


def test_max_buildable_names_the_limiting_component(books: dict[str, Any]) -> None:
    bom = dining_set_bom(books)
    with org_context(books["org"]):
        result = max_buildable(bom, books["main"])
        assert result.quantity == 2 and result.limiting is not None
        assert result.limiting.component.code == "HW-12"
        assert [(a.line.component.code, a.on_hand, a.can_build) for a in result.components] == [
            ("TB-200", D("9"), D(9)),
            ("CH-100", D("26"), D(6)),
            ("HW-12", D("3"), D(2)),
            ("GL-1", D("96"), D(376)),
        ]
        Item._base_manager.filter(pk=books["kit"].pk).update(allow_backorder=True)
        result = max_buildable(bom, books["main"])
        assert result.quantity == 6 and result.limiting is not None
        assert result.limiting.component.code == "CH-100"
        kit = result.components[2]
        assert kit.backorder_allowed and kit.can_build is None
        empty = max_buildable(bom, books["store"])
        assert empty.quantity == 0 and empty.limiting is not None
        assert empty.limiting.component.code == "TB-200"
        Item._base_manager.filter(organisation=books["org"]).update(allow_backorder=True)
        assert max_buildable(bom, books["store"]).quantity is None


def test_needed_rounds_up_to_the_component_precision(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        kit = Item.objects.get(pk=books["kit"].pk)
        assert needed(D("1"), D("5"), 3, kit) == D("3.15")
        assert needed(D("0.333333"), 0, 1, kit) == D("0.3334")  # 4 decimals, up
        kit.quantity_precision = 0
        assert needed(D("1"), D("5"), 3, kit) == D("4")
        kit.quantity_precision = 4
        kit.tracking_mode = TrackingMode.SERIAL
        assert needed(D("1"), D("5"), 10, kit) == D("11")  # whole serial numbers
        assert needed(D("1"), 0, 10, kit) == D("10")


def test_max_buildable_lowers_for_rounded_up_needs(books: dict[str, Any]) -> None:
    # 3 kits, gross 0.75 per set → 4 sets; with 2 decimals 0.333333 → never more than on hand.
    bom = dining_set_bom(
        books,
        item="table",
        lines=[BomLineInput(books["kit"], D("0.333333"))],
    )
    with org_context(books["org"]):
        Item._base_manager.filter(pk=books["kit"].pk).update(quantity_precision=2)
        result = max_buildable(bom, books["main"])
        kit = Item.objects.get(pk=books["kit"].pk)
        assert result.quantity is not None
        assert needed(D("0.333333"), 0, result.quantity, kit) <= D("3")
        assert needed(D("0.333333"), 0, result.quantity + 1, kit) > D("3")
