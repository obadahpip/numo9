"""H-05-T11 — LandedCostAllocation: a bill line's freight allocated to goods receipts.

Freight 100 over 3 receipts allocates exactly 100.00 (by value; by quantity the penny goes to the
largest line); the part still on hand revalues the receipts (Dr Inventory), the part already sold
goes to COGS, both Cr the bill line's account; refusals; a voided bill takes it back. Hypothesis:
the split always adds up to the amount."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.inventory.accounts import cogs_account, grni_account, inventory_account
from numo9.inventory.landed_cost import apply, plan, split
from numo9.inventory.locations import default_location
from numo9.inventory.models import InventoryError, ItemCost, LandedCostAllocation, StockMovement
from numo9.ledger.models import Account
from numo9.orgsettings.service import get_settings
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.purchases.bill_posting import void as void_bill
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill, bill_books
from tests.costing_helpers import D, move, tied, use_method
from tests.inventory_books import balance
from tests.inventory_helpers import tracked_item

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    """The E-02 bill books with the H-04 stock accounts, a chair and a table."""
    made = bill_books()
    org = made["org"]
    with org_context(org):
        settings_row = get_settings(org)
        settings_row.bill_requires_supplier_invoice_no = False
        settings_row.save()
    made["chair"] = tracked_item(org)
    made["table"] = tracked_item(org, "TB-200", name="Oak table")
    with org_context(org):
        made["inventory"] = inventory_account(made["chair"])
        made["cogs"] = cogs_account(made["chair"])
        made["grni"] = grni_account(org)
        made["main"] = default_location(org)
        made["freight"] = (
            Account.objects.filter(type="expense")
            .exclude(pk=made["cogs"].pk)
            .exclude(subtype="cost_of_sales")
            .order_by("code")
            .first()
        )
    return made


def receipts(books: dict[str, Any]) -> list[StockMovement]:
    return [
        move(books, "20", "57.95"),
        move(books, "4", "171.00", item=books["table"]),
        move(books, "10", "57.95"),
    ]


def freight(books: dict[str, Any], amount: str = "100.00") -> Any:
    made = approve_bill(bill(books, [("1", amount)], account=books["freight"]), books["owner"])
    with org_context(books["org"]):
        return made.lines.get()


def ids(rows: list[StockMovement]) -> list[str]:
    return [str(r.public_id) for r in rows]


def test_freight_100_over_3_receipts_allocates_exactly_100(books: dict[str, Any]) -> None:
    rows = receipts(books)
    line = freight(books)
    preview = plan(line, ids(rows))
    assert [s.amount for s in preview.shares] == [D("47.84"), D("28.24"), D("23.92")]
    allocation = apply(line, ids(rows), user=books["owner"])
    with org_context(books["org"]):
        shares = list(allocation.lines.order_by("pk"))
        assert sum((s.amount for s in shares), D(0)) == D("100.00")
        assert all(s.sold_amount == 0 and s.revaluation_id for s in shares)
        chair = ItemCost.objects.get(item=books["chair"])
    assert chair.value == D("1810.26")  # 1,738.50 + 47.84 + 23.92
    assert balance(books["freight"], allocation.journal_entry) == D("-100.00")
    assert balance(books["inventory"], allocation.journal_entry) == D("100.00")
    assert tied(books)


def test_by_quantity_penny_to_the_largest_line(books: dict[str, Any]) -> None:
    rows = [move(books, "1", "10.00"), move(books, "1", "10.00"), move(books, "1", "10.00")]
    assert [s.amount for s in plan(freight(books), ids(rows), "quantity").shares] == [
        D("33.34"),
        D("33.33"),
        D("33.33"),
    ]
    assert split(D("100.00"), [D(1), D(5), D(1)]) == [D("14.29"), D("71.42"), D("14.29")]


def test_sold_part_goes_to_cogs_fifo(books: dict[str, Any]) -> None:
    use_method(books, "fifo")
    first = move(books, "20", "50.00")
    move(books, "-8")  # 8 of the first receipt sold
    line = freight(books, "40.00")
    allocation = apply(line, ids([first]), user=books["owner"])
    with org_context(books["org"]):
        [share] = allocation.lines.all()
    assert (share.on_hand_qty, share.on_hand_amount, share.sold_amount) == (
        D("12"),
        D("24.00"),
        D("16.00"),
    )
    assert balance(books["cogs"], allocation.journal_entry) == D("16.00")
    assert tied(books)


def test_zero_quantity_receipt_after_sale_all_to_cogs(books: dict[str, Any]) -> None:
    first = move(books, "5", "50.00")
    move(books, "-5")
    allocation = apply(freight(books, "30.00"), ids([first]), user=books["owner"])
    with org_context(books["org"]):
        [share] = allocation.lines.all()
        assert share.revaluation_id is None and share.sold_amount == D("30.00")
        assert not StockMovement.objects.filter(type="revaluation").exists()
    assert balance(books["cogs"], allocation.journal_entry) == D("30.00")
    assert tied(books)


def test_refusals(books: dict[str, Any]) -> None:
    rows = receipts(books)
    draft = bill(books, [("1", "100.00")])
    with org_context(books["org"]):
        draft_line = draft.lines.get()
    with pytest.raises(InventoryError) as caught:
        plan(draft_line, ids(rows))
    assert caught.value.error_list[0].code == "inventory.landed_cost.bill_not_posted"
    line = freight(books)
    with pytest.raises(InventoryError) as weight:
        plan(line, ids(rows), "weight", {ids(rows)[0]: "12"})
    assert weight.value.error_dict["weights"][0].code == "inventory.landed_cost.weight"
    with pytest.raises(InventoryError) as empty:
        plan(line, [])
    assert empty.value.error_list[0].code == "inventory.landed_cost.no_receipts"
    weights = dict.fromkeys(ids(rows), "10")
    assert [s.amount for s in plan(line, ids(rows), "weight", weights).shares] == [
        D("33.34"),
        D("33.33"),
        D("33.33"),
    ]
    apply(line, ids(rows), user=books["owner"])
    with pytest.raises(InventoryError) as twice:
        apply(line, ids(rows), user=books["owner"])
    assert twice.value.error_list[0].code == "inventory.landed_cost.already_allocated"


def test_voided_bill_takes_the_landed_cost_back(books: dict[str, Any]) -> None:
    rows = receipts(books)
    line = freight(books)
    allocation = apply(line, ids(rows), user=books["owner"])
    with org_context(books["org"]):
        bill_doc = line.document
    void_bill(bill_doc, books["owner"], reason="Wrong supplier")
    with org_context(books["org"]):
        allocation = LandedCostAllocation.objects.get(pk=allocation.pk)
        chair = ItemCost.objects.get(item=books["chair"])
    assert allocation.status == "reversed" and allocation.reversal_entry_id
    assert chair.value == D("1738.50")
    assert balance(books["freight"]) == D("0.00")
    assert tied(books)


@settings(max_examples=300, deadline=None)
@given(
    amount=st.decimals(min_value=D("0.01"), max_value=D("99999999.99"), places=2),
    weights=st.lists(
        st.decimals(min_value=D("0.000001"), max_value=D("1000000"), places=6),
        min_size=1,
        max_size=12,
    ),
)
def test_split_always_adds_up_to_the_amount(amount: Decimal, weights: list[Decimal]) -> None:
    parts = split(amount, weights)
    assert sum(parts, D(0)) == amount
    assert all(p == p.quantize(D("0.01")) for p in parts)
