"""H-03-T05 — ``StockLevelService.apply``: the row-locked on-hand change with the negative check.

Acceptance: an issue beyond on hand raises ``InsufficientStock`` naming the quantity and the
location (§3.5 message) unless back-ordering is allowed for the item (its own setting, else the
organisation default); two threads issuing the last unit at the same time — one wins, the other
gets ``InsufficientStock`` (row lock); opposite-order changes don't deadlock (lock order item id,
location id); a back-dated issue is checked against the lowest on hand from its date onwards,
given by the as-of provider — tested here with a stub provider and with the current-level
fallback (no stock movements exist until H-04-T02).
"""

from __future__ import annotations

import datetime as dt
import threading
import time
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection

from numo9.inventory.locations import default_location
from numo9.inventory.models import InventoryError, Location, LocationStatus, StockLevel
from numo9.inventory.stock import (
    CurrentLevelProvider,
    InsufficientStock,
    LowestOnHand,
    StockChange,
    StockLevelService,
    as_of_provider,
    format_qty,
    using_as_of_provider,
)
from numo9.items.models import Item, ItemType
from numo9.orgsettings.service import get_settings
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import location, tracked_item

apply = StockLevelService.apply
NOV_3 = dt.date(2026, 11, 3)
NOV_10 = dt.date(2026, 11, 10)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def main(org: Organisation) -> Location:
    with org_context(org):
        found = default_location(org)
        found.name = "Main Warehouse"
        found.save()
    return found


def on_hand(item: Item, where: Location) -> Decimal:
    return StockLevel._base_manager.get(item=item, location=where).qty_on_hand


# ---- acceptance: insufficient stock -------------------------------------------------------------


@pytest.mark.django_db
def test_an_issue_beyond_on_hand_names_the_quantity_and_the_location(
    org: Organisation, main: Location
) -> None:
    chair = tracked_item(org, sku="CH-100")
    apply(6, chair, main)
    with pytest.raises(InsufficientStock) as caught:
        apply(-8, chair, main)
    assert str(caught.value.message) == (
        "Only 6 units of SKU CH-100 are in Main Warehouse. Reduce the quantity to 6, choose "
        "another location, or turn on back-ordering for this item."
    )
    assert caught.value.code == "inventory.stock.insufficient"
    assert caught.value.status_code == 409
    assert (caught.value.on_hand, caught.value.requested) == (Decimal(6), Decimal(8))
    assert on_hand(chair, main) == 6  # nothing changed


@pytest.mark.django_db
def test_an_issue_with_nothing_on_hand_says_so(org: Organisation, main: Location) -> None:
    chair = tracked_item(org)
    apply(Decimal("0.5"), chair, main)
    with pytest.raises(InsufficientStock) as caught:
        apply(-1, chair, main)
    assert "Only 0.5 units of CH-100 are in Main Warehouse" in str(caught.value.message)
    apply(Decimal("-0.5"), chair, main)
    with pytest.raises(InsufficientStock) as caught:
        apply(-1, chair, main)
    assert str(caught.value.message) == (
        "No units of CH-100 are in Main Warehouse. Choose another location, or turn on "
        "back-ordering for this item."
    )


@pytest.mark.django_db
def test_receipts_and_exact_issues_change_on_hand(org: Organisation, main: Location) -> None:
    chair = tracked_item(org)
    level = apply(Decimal("10.25"), chair, main)
    assert level.qty_on_hand == Decimal("10.25") and level.location == main
    apply("-10.25", chair, main)
    assert on_hand(chair, main) == 0
    assert StockLevel._base_manager.filter(item=chair).count() == 1  # one row, reused


@pytest.mark.django_db
def test_back_ordering_on_the_item_allows_negative_stock(org: Organisation, main: Location) -> None:
    chair = tracked_item(org, allow_backorder=True)
    apply(-3, chair, main)
    assert on_hand(chair, main) == -3


@pytest.mark.django_db
def test_the_organisation_default_applies_to_items_without_their_own_setting(
    org: Organisation, main: Location
) -> None:
    with org_context(org):
        row = get_settings(org)
        row.inventory_allow_backorder = True
        row.save()
    follows, refuses = (
        tracked_item(org, "CH-100"),
        tracked_item(org, "CH-200", allow_backorder=False),
    )
    apply(-2, follows, main)
    assert on_hand(follows, main) == -2
    with pytest.raises(InsufficientStock):
        apply(-2, refuses, main)


@pytest.mark.django_db
def test_an_item_already_below_zero_is_not_issued_further_once_back_ordering_is_off(
    org: Organisation, main: Location
) -> None:
    chair = tracked_item(org, allow_backorder=True)
    apply(-2, chair, main)
    with org_context(org):
        chair.allow_backorder = False
        chair.save()
    with pytest.raises(InsufficientStock) as caught:
        apply(-1, chair, main)
    assert caught.value.message.startswith("No units of CH-100")
    apply(5, chair, main)  # receipts always pass
    assert on_hand(chair, main) == 3


# ---- rules --------------------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("kind", [ItemType.SERVICE, ItemType.UNTRACKED])
def test_services_and_untracked_items_never_change_stock(
    org: Organisation, main: Location, kind: str
) -> None:
    with org_context(org):
        item = Item(organisation=org, code="SV-1", name="Assembly", type=kind)
        item.save()
    with pytest.raises(InventoryError) as caught:
        apply(1, item, main)
    assert caught.value.code == "inventory.stock.not_tracked"
    assert not StockLevel._base_manager.filter(item=item).exists()


@pytest.mark.django_db
def test_an_archived_or_foreign_location_is_refused(org: Organisation, main: Location) -> None:
    chair = tracked_item(org)
    van = location(org, "VAN2", "Van 2", status=LocationStatus.ARCHIVED)
    with pytest.raises(InventoryError) as caught:
        apply(1, chair, van)
    assert caught.value.code == "inventory.stock.location_archived"
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    with pytest.raises(InventoryError) as caught:
        apply(1, chair, default_location(other))
    assert caught.value.code == "inventory.stock.location"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("value", "code"),
    [("abc", "inventory.stock.quantity"), ("NaN", "inventory.stock.quantity"),
     ("0.0000001", "inventory.stock.quantity_precision")],
)  # fmt: skip
def test_quantities_are_numbers_with_six_decimals_at_most(
    org: Organisation, main: Location, value: str, code: str
) -> None:
    with pytest.raises(InventoryError) as caught:
        apply(value, tracked_item(org), main)
    assert caught.value.code == code


@pytest.mark.django_db
def test_apply_many_is_all_or_nothing(org: Organisation, main: Location) -> None:
    chair, table = tracked_item(org, "CH-100"), tracked_item(org, "TB-220")
    apply(5, chair, main)
    with pytest.raises(InsufficientStock):
        StockLevelService.apply_many(
            [StockChange(chair, main, Decimal(-2)), StockChange(table, main, Decimal(-1))]
        )
    assert on_hand(chair, main) == 5  # the chair's issue rolled back with the table's


@pytest.mark.django_db
def test_apply_many_locks_in_item_then_location_order_and_answers_in_given_order(
    org: Organisation, main: Location, monkeypatch: pytest.MonkeyPatch
) -> None:
    from numo9.inventory import stock

    store = location(org, "MTL", "Montréal Store")
    chair, table = tracked_item(org, "CH-100"), tracked_item(org, "TB-220")
    seen: list[tuple[int, int]] = []
    real = stock._locked_level

    def spy(change: StockChange) -> StockLevel:
        seen.append(change.lock_key)
        return real(change)

    monkeypatch.setattr(stock, "_locked_level", spy)
    given = [
        StockChange(table, store, Decimal(1)),
        StockChange(chair, store, Decimal(2)),
        StockChange(table, main, Decimal(3)),
        StockChange(chair, main, Decimal(4)),
    ]
    rows = StockLevelService.apply_many(given)
    assert seen == sorted(seen)
    assert [r.qty_on_hand for r in rows] == [1, 2, 3, 4]


@pytest.mark.django_db
def test_format_qty() -> None:
    assert [format_qty(Decimal(v)) for v in ("6.000000", "2.500000", "12345", "0")] == [
        "6",
        "2.5",
        "12,345",
        "0",
    ]


# ---- as-of check (back-dated movements) --------------------------------------------------------


class StubProvider:
    """Stands in for the movement ledger (H-03-T06): a fixed lowest on hand from a date."""

    def __init__(self, qty: str, on: dt.date) -> None:
        self.answer = LowestOnHand(Decimal(qty), on)
        self.calls: list[tuple[int, dt.date]] = []

    def lowest_on_hand_from(self, level: StockLevel, as_of_date: dt.date) -> LowestOnHand:
        self.calls.append((level.pk, as_of_date))
        return self.answer


@pytest.mark.django_db
def test_the_current_level_is_the_fallback_until_movements_exist(
    org: Organisation, main: Location
) -> None:
    assert isinstance(as_of_provider(), CurrentLevelProvider)
    chair = tracked_item(org)
    apply(4, chair, main)
    apply(-4, chair, main, as_of_date=NOV_3)  # fits: the current level is 4
    assert on_hand(chair, main) == 0
    with pytest.raises(InsufficientStock) as caught:
        apply(-1, chair, main, as_of_date=NOV_3)
    assert caught.value.code == "inventory.stock.insufficient"  # the current check came first


@pytest.mark.django_db
def test_a_back_dated_issue_that_would_leave_a_later_date_short_is_refused(
    org: Organisation, main: Location
) -> None:
    chair = tracked_item(org, sku="CH-100")
    apply(10, chair, main)  # 10 on hand today …
    provider = StubProvider("2", NOV_10)  # … but only 2 on 10 Nov (a later issue of 8)
    with using_as_of_provider(provider), pytest.raises(InsufficientStock) as caught:
        apply(-3, chair, main, as_of_date=NOV_3)
    assert caught.value.code == "inventory.stock.insufficient_as_of"
    assert str(caught.value.message) == (
        "On 10 Nov 2026 only 2 units of SKU CH-100 are in Main Warehouse, so an issue of 3 dated "
        "3 Nov 2026 would leave it short. Date the issue later, reduce the quantity to 2, or "
        "record the receipt first."
    )
    assert (caught.value.as_of, caught.value.on_date) == (NOV_3, NOV_10)
    assert on_hand(chair, main) == 10
    level = StockLevel._base_manager.get(item=chair, location=main)
    assert provider.calls == [(level.pk, NOV_3)]
    with using_as_of_provider(provider):
        apply(-2, chair, main, as_of_date=NOV_3)  # fits on every later date
    assert on_hand(chair, main) == 8
    assert isinstance(as_of_provider(), CurrentLevelProvider)  # restored


@pytest.mark.django_db
def test_the_as_of_check_is_skipped_for_receipts_undated_changes_and_back_orders(
    org: Organisation, main: Location
) -> None:
    chair = tracked_item(org)
    backordered = tracked_item(org, "CH-200", allow_backorder=True)
    provider = StubProvider("0", NOV_10)
    with using_as_of_provider(provider):
        apply(5, chair, main, as_of_date=NOV_3)
        apply(-1, chair, main)
        apply(-1, backordered, main, as_of_date=NOV_3)
    assert provider.calls == []


# ---- concurrency --------------------------------------------------------------------------------


class SlowProvider(CurrentLevelProvider):
    """The fallback, slowed down: whoever holds the row lock keeps it a while."""

    def lowest_on_hand_from(self, level: StockLevel, as_of_date: dt.date) -> LowestOnHand:
        time.sleep(0.4)
        return super().lowest_on_hand_from(level, as_of_date)


def run_together(*jobs: Callable[[], Any]) -> list[Any]:
    """Run the jobs in threads (each with its own database connection), started together;
    returns each job's result or the exception it raised."""
    barrier = threading.Barrier(len(jobs))
    results: list[Any] = [None] * len(jobs)

    def runner(index: int, job: Callable[[], Any]) -> None:
        try:
            barrier.wait()
            results[index] = job()
        except Exception as error:  # noqa: BLE001 - the test inspects it
            results[index] = error
        finally:
            connection.close()

    threads = [threading.Thread(target=runner, args=(i, j)) for i, j in enumerate(jobs)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return results


@pytest.mark.django_db(transaction=True)
def test_two_threads_issuing_the_last_unit_one_wins(org: Organisation, main: Location) -> None:
    chair = tracked_item(org)
    apply(1, chair, main)

    def issue_last() -> StockLevel:
        return apply(-1, Item._base_manager.get(pk=chair.pk), main, as_of_date=NOV_3)

    with using_as_of_provider(SlowProvider()):
        results = run_together(issue_last, issue_last)
    won = [r for r in results if isinstance(r, StockLevel)]
    lost = [r for r in results if isinstance(r, InsufficientStock)]
    assert len(won) == 1 and len(lost) == 1, results
    assert lost[0].message.startswith("No units of CH-100 are in Main Warehouse")
    assert on_hand(chair, main) == 0


@pytest.mark.django_db(transaction=True)
def test_opposite_transfers_at_the_same_time_do_not_deadlock(
    org: Organisation, main: Location
) -> None:
    store = location(org, "MTL", "Montréal Store")
    chair = tracked_item(org)
    StockLevelService.apply_many(
        [StockChange(chair, main, Decimal(5)), StockChange(chair, store, Decimal(5))]
    )

    def transfer(source: Location, target: Location) -> Callable[[], list[StockLevel]]:
        return lambda: StockLevelService.apply_many(
            [
                StockChange(chair, source, Decimal(-1), NOV_3),
                StockChange(chair, target, Decimal(1), NOV_3),
            ]
        )

    with using_as_of_provider(SlowProvider()):
        results = run_together(transfer(main, store), transfer(store, main))
    assert all(isinstance(r, list) for r in results), results
    assert (on_hand(chair, main), on_hand(chair, store)) == (Decimal(5), Decimal(5))
