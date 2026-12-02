"""I-01-T11: create assets from a bill line — one, or the line split into N with the totals
checked against the line's amount net of recoverable tax."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.from_bill import Split, create_from_bill_line, even_costs, remaining_cost
from numo9.assets.models import AssetsError, AssetStatus
from numo9.tenancy.context import org_context

from .asset_helpers import asset_books, asset_type, posted_asset_bill

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    found: dict[str, Any] = asset_books()
    return found


def first_line(bill: Any) -> Any:
    with org_context(bill.organisation):
        return bill.lines.get()


def codes(error: AssetsError) -> set[str]:
    return {e.code or "" for errors in error.error_dict.values() for e in errors}


def test_one_asset_takes_the_line_net_of_recoverable_tax(books: dict[str, Any]) -> None:
    bill = posted_asset_bill(books, [("1", "2400.00")], tax="purchase.ON.standard")
    line = first_line(bill)
    with org_context(books["org"]):
        line.description = "Boardroom table"
        line.save(update_fields=["description"])
    [asset] = create_from_bill_line(line, books["owner"])
    assert asset.cost == D("2400.00")  # the 312.00 HST is claimed back (ITC)
    assert asset.status == AssetStatus.DRAFT and asset.source_bill_line == line
    assert asset.name == "Boardroom table"
    assert asset.asset_type == books["furniture"]
    assert (asset.purchase_date, asset.in_service_date) == (bill.date, bill.date)
    # Defaults from the type: straight-line 10 years, Class 8 in force on the bill date.
    assert (asset.book_method, asset.useful_life_months) == ("sl", 120)
    assert asset.cca_class is not None and asset.cca_class.class_no == "8"
    assert asset.half_year_rule is True
    assert remaining_cost(line) == D("0.00")
    with pytest.raises(AssetsError) as again:
        create_from_bill_line(line, books["owner"])
    assert codes(again.value) == {"assets.asset.line_allocated"}


def test_tax_that_cant_be_claimed_is_part_of_the_cost() -> None:
    books = asset_books("Unregistered Studio", gst_registered=False)
    bill = posted_asset_bill(books, [("1", "1000.00")], tax="purchase.ON.standard")
    [asset] = create_from_bill_line(first_line(bill), books["owner"])
    assert asset.cost == D("1130.00")


def test_split_evenly_with_the_penny_on_the_last(books: dict[str, Any]) -> None:
    assert even_costs(D("1000.00"), 3) == [D("333.33"), D("333.33"), D("333.34")]
    bill = posted_asset_bill(books, [("3", "333.3333")], number="SPLIT-3")
    line = first_line(bill)
    assets = create_from_bill_line(line, books["owner"], count=3)
    assert sum(a.cost for a in assets) == D("1000.00")
    assert [a.name.split(" (")[1] for a in assets] == ["1 of 3)", "2 of 3)", "3 of 3)"]
    with org_context(books["org"]):
        assert line.fixed_assets.count() == 3


def test_split_totals_must_equal_the_line(books: dict[str, Any]) -> None:
    bill = posted_asset_bill(books, [("1", "5000.00")], tax="purchase.ON.standard", number="S-2")
    line = first_line(bill)
    with pytest.raises(AssetsError) as short:
        create_from_bill_line(
            line,
            splits=[Split("Desk", D("3000.00")), Split("Chair", D("1999.99"))],
        )
    assert codes(short.value) == {"assets.asset.split_total"}
    assert "difference 0.01" in short.value.messages[0]
    with pytest.raises(AssetsError) as partial:
        create_from_bill_line(line, splits=[Split("Desk", D("3000.00")), Split("Chair")])
    assert codes(partial.value) == {"assets.asset.split_costs_partial"}
    with pytest.raises(AssetsError) as zero:
        create_from_bill_line(line, splits=[Split("Desk", D("5000.00")), Split("Chair", D("0"))])
    assert codes(zero.value) == {"assets.asset.split_zero"}
    with org_context(books["org"]):
        assert line.fixed_assets.count() == 0  # nothing created by a refused split
    desk, chair = create_from_bill_line(
        line,
        books["owner"],
        splits=[
            Split("Desk", D("3000.00"), serial_number="D-1", location="Office 2"),
            Split("Chair", D("2000.00")),
        ],
        register=True,
    )
    assert (desk.name, desk.serial_number, desk.location) == ("Desk", "D-1", "Office 2")
    assert desk.status == chair.status == AssetStatus.REGISTERED


def test_line_must_be_posted_and_on_an_asset_type_account(books: dict[str, Any]) -> None:
    from tests.bill_helpers import bill as draft_bill

    pending = draft_bill(books, [("1", "100.00")], account=books["cost"], supplier_invoice_no="P")
    with pytest.raises(AssetsError) as unposted:
        create_from_bill_line(first_line(pending))
    assert codes(unposted.value) == {"assets.asset.source_bill_not_posted"}
    expense = posted_asset_bill(books, [("1", "90.00")], account=books["expense"], number="X-1")
    with pytest.raises(AssetsError) as no_type:
        create_from_bill_line(first_line(expense))
    assert codes(no_type.value) == {"assets.asset.no_type_for_account"}
    other = asset_type(books["org"], "Computers", cost="1630", accum="1631")
    furniture_line = first_line(posted_asset_bill(books, [("1", "50.00")], number="X-2"))
    with pytest.raises(AssetsError) as mismatch:
        create_from_bill_line(furniture_line, asset_type=other)
    assert codes(mismatch.value) == {"assets.asset.source_account"}
    with pytest.raises(AssetsError) as too_many:
        create_from_bill_line(furniture_line, count=501)
    assert codes(too_many.value) == {"assets.asset.split_count"}


def test_foreign_currency_bill_line_at_the_bill_rate(books: dict[str, Any]) -> None:
    from numo9.assets.links import bill_line_cost

    bill = posted_asset_bill(books, [("1", "1000.00")], number="USD-1")
    line = first_line(bill)
    with org_context(books["org"]):
        type(bill)._base_manager.filter(pk=bill.pk).update(
            currency="USD", exchange_rate=D("1.3650")
        )
        line = type(line)._base_manager.get(pk=line.pk)
    assert bill_line_cost(line) == D("1365.00")
    assert bill.date == dt.date(2026, 6, 15)
