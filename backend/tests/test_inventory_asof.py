"""H-03-T06 — as-of on hand: Σ movements dated on or before the date, per location, several
locations or all; the pivot's figures per item × location; the movement-ledger provider of the
back-dated check (lowest on hand from a date onwards, later issues included)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.asof import (
    MovementLedgerProvider,
    on_hand_as_of,
    on_hand_by_item_location,
)
from numo9.inventory.models import MovementType, StockLevel, StockMovement
from numo9.inventory.stock import InsufficientStock, StockLevelService, as_of_provider
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import location, tracked_item

pytestmark = pytest.mark.django_db
NOV = {day: dt.date(2026, 11, day) for day in range(1, 31)}


@pytest.fixture
def books() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    main = location(org, "MAIN", "Main Warehouse")
    return {
        "org": org,
        "chair": tracked_item(org),
        "table": tracked_item(org, "TB-200", name="Maple table"),
        "main": main,
        "bin": location(org, "MAIN-A-01", "Bin A-01", parent=main),
        "store": location(org, "MTL", "Montréal Store"),
    }


def move(books: dict[str, Any], item: str, where: str, day: int, qty: str) -> StockMovement:
    """A movement and its level change, the way MovementService records them (level first)."""
    org = books["org"]
    with org_context(org):
        StockLevelService.apply(Decimal(qty), books[item], books[where])
        made = StockMovement(
            organisation=org,
            item=books[item],
            location=books[where],
            date=NOV[day],
            type=MovementType.RECEIPT if Decimal(qty) > 0 else MovementType.ISSUE,
            base_qty=Decimal(qty),
        )
        made.save()
        return made


def test_on_hand_is_the_sum_of_movements_up_to_the_date(books: dict[str, Any]) -> None:
    move(books, "chair", "main", 2, "10")
    move(books, "chair", "main", 5, "-4")
    move(books, "chair", "store", 6, "7")
    move(books, "chair", "bin", 8, "3")
    move(books, "table", "main", 3, "2")
    chair = books["chair"]
    with org_context(books["org"]):
        assert on_hand_as_of(chair, NOV[1], books["main"]) == 0
        assert on_hand_as_of(chair, NOV[2], books["main"]) == 10  # the date itself counts
        assert on_hand_as_of(chair, NOV[5], books["main"]) == 6
        assert on_hand_as_of(chair, NOV[30], books["main"]) == 6
        assert on_hand_as_of(chair, NOV[30], [books["main"], books["bin"]]) == 9
        assert on_hand_as_of(chair, NOV[7]) == 13  # every location
        assert on_hand_as_of(chair, NOV[30], []) == 0
        pivot = on_hand_by_item_location(books["org"], NOV[6])
    assert pivot == {
        (chair.pk, books["main"].pk): Decimal(6),
        (chair.pk, books["store"].pk): Decimal(7),
        (books["table"].pk, books["main"].pk): Decimal(2),
    }
    with org_context(books["org"]):
        only = on_hand_by_item_location(
            books["org"], NOV[30], items=[chair], locations=[books["bin"]]
        )
    assert only == {(chair.pk, books["bin"].pk): Decimal(3)}


def test_other_organisations_movements_never_count(books: dict[str, Any]) -> None:
    move(books, "chair", "main", 2, "10")
    other = Organisation.objects.create(name="Other Ltd.")
    theirs = {"org": other, "chair": tracked_item(other), "main": location(other, "MAIN", "Main")}
    move(theirs, "chair", "main", 2, "99")
    with org_context(books["org"]):
        assert on_hand_by_item_location(books["org"], NOV[30]) == {
            (books["chair"].pk, books["main"].pk): Decimal(10)
        }


def test_the_ledger_provider_is_installed_and_finds_the_lowest_later_on_hand(
    books: dict[str, Any],
) -> None:
    assert isinstance(as_of_provider(), MovementLedgerProvider)
    move(books, "chair", "main", 1, "10")
    move(books, "chair", "main", 10, "-8")  # 2 left from 10 Nov
    move(books, "chair", "main", 20, "5")
    with org_context(books["org"]):
        level = StockLevel.objects.get(item=books["chair"], location=books["main"])
        lowest = MovementLedgerProvider().lowest_on_hand_from(level, NOV[3])
        assert (lowest.qty, lowest.on) == (Decimal(2), NOV[10])
        assert MovementLedgerProvider().lowest_on_hand_from(level, NOV[25]).qty == 7
        # An issue of 3 dated 3 Nov would leave the 10 Nov issue short: refused, naming 10 Nov.
        with pytest.raises(InsufficientStock) as caught:
            StockLevelService.apply(-3, books["chair"], books["main"], as_of_date=NOV[3])
        assert (caught.value.on_date, caught.value.on_hand) == (NOV[10], Decimal(2))
        StockLevelService.apply(-2, books["chair"], books["main"], as_of_date=NOV[3])  # fits


def test_stock_changed_without_movements_counts_from_the_start(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        level = StockLevelService.apply(4, books["chair"], books["main"])
        lowest = MovementLedgerProvider().lowest_on_hand_from(level, NOV[3])
    assert (lowest.qty, lowest.on) == (Decimal(4), NOV[3])
