"""H-04-T05 — MovementService.record(): stock, cost and journal in one transaction.

A receipt of 10 @ 5.00 posts Dr Inventory 50 / Cr GRNI 50; an issue takes its cost from the
costing service (H-05; the fixed-cost stub until then) and posts Dr COGS / Cr Inventory; a
movement without a contra (transfer) posts no journal; any refusal (insufficient stock, a lock
date, a zero quantity) leaves no stock, no journal and no movement; the costing service can be
replaced (the H-05 interface)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.costing import FixedCostStub, using_costing_service
from numo9.inventory.models import InventoryError, MovementType, StockLevel, StockMovement
from numo9.inventory.movements import MovementLine, MovementService
from numo9.inventory.stock import InsufficientStock
from numo9.ledger.models import JournalEntry
from numo9.orgsettings.locks import LockedPeriod
from numo9.orgsettings.models import LockDate, LockModule
from numo9.tenancy.context import org_context
from tests.inventory_books import balance, stock_books
from tests.inventory_helpers import tracked_item

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 20)


@pytest.fixture
def books() -> dict[str, Any]:
    return stock_books()


def record(books: dict[str, Any], *lines: MovementLine, **kw: Any) -> Any:
    with org_context(books["org"]):
        return MovementService.record(
            list(lines),
            date=kw.pop("date", DAY),
            source_type="tests.source",
            source_id="S-1",
            user=books["owner"],
            **kw,
        )


def receipt(books: dict[str, Any], qty: str = "10", cost: str | None = "5.00") -> MovementLine:
    return MovementLine(
        books["chair"],
        books["main"],
        Decimal(qty),
        MovementType.RECEIPT,
        unit_cost=Decimal(cost) if cost is not None else None,
        contra_account=books["grni"],
    )


def on_hand(books: dict[str, Any], where: str = "main") -> Decimal:
    with org_context(books["org"]):
        level = StockLevel.objects.filter(item=books["chair"], location=books[where]).first()
        return Decimal(level.qty_on_hand) if level else Decimal(0)


def test_receipt_of_ten_at_five_posts_inventory_against_grni(books: dict[str, Any]) -> None:
    done = record(books, receipt(books), module=LockModule.AP, narration="GRN")
    entry = done.journal_entry
    assert entry is not None and entry.status == "posted"
    assert (balance(books["inventory"], entry), balance(books["grni"], entry)) == (
        Decimal("50.00"),
        Decimal("-50.00"),
    )
    [movement] = done.movements
    assert (movement.base_qty, movement.unit_cost, movement.total_cost) == (
        Decimal("10"),
        Decimal("5.000000"),
        Decimal("50.00"),
    )
    assert movement.journal_entry_id == entry.pk and movement.source_id == "S-1"
    assert (entry.source_type, entry.source_id) == ("tests.source", "S-1")
    assert on_hand(books) == 10


def test_issue_costs_from_the_stub_and_posts_cogs(books: dict[str, Any]) -> None:
    record(books, receipt(books))
    done = record(
        books,
        MovementLine(
            books["chair"],
            books["main"],
            Decimal("-4"),
            MovementType.ISSUE,
            contra_account=books["cogs"],
        ),
    )
    [movement] = done.movements
    assert (movement.unit_cost, movement.total_cost) == (Decimal("5.000000"), Decimal("-20.00"))
    assert balance(books["cogs"], done.journal_entry) == Decimal("20.00")
    assert balance(books["inventory"], done.journal_entry) == Decimal("-20.00")
    assert on_hand(books) == 6


def test_stub_falls_back_to_the_last_receipt_cost(books: dict[str, Any]) -> None:
    plain = tracked_item(books["org"], "TB-200", name="Maple table")
    assert FixedCostStub().fixed_cost(plain) == 0
    line = MovementLine(
        plain, books["main"], Decimal("2"), MovementType.RECEIPT, Decimal("310"), books["grni"]
    )
    record(books, line)
    with org_context(books["org"]):
        assert FixedCostStub().fixed_cost(plain) == Decimal("310")


def test_a_transfer_without_contra_posts_no_journal(books: dict[str, Any]) -> None:
    record(books, receipt(books))
    done = record(
        books,
        MovementLine(books["chair"], books["main"], Decimal("-3"), MovementType.TRANSFER_OUT),
        MovementLine(books["chair"], books["store"], Decimal("3"), MovementType.TRANSFER_IN),
    )
    assert done.journal_entry is None
    assert [m.total_cost for m in done.movements] == [Decimal("-15.00"), Decimal("15.00")]
    assert (on_hand(books), on_hand(books, "store")) == (Decimal(7), Decimal(3))


def nothing_written(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        assert not StockMovement.objects.exists()
        assert not JournalEntry.objects.filter(source_type="tests.source").exists()
    assert on_hand(books) == 0


def test_insufficient_stock_rolls_everything_back(books: dict[str, Any]) -> None:
    issue = MovementLine(
        books["chair"],
        books["main"],
        Decimal("-1"),
        MovementType.ISSUE,
        contra_account=books["cogs"],
    )
    with pytest.raises(InsufficientStock):
        record(books, receipt(books, "0.5"), issue, issue)  # 0.5 in, 2 out
    nothing_written(books)


def test_a_lock_date_refuses_even_without_a_journal(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        LockDate(organisation=books["org"], module="gl", level="everyone", date=DAY).save()
    with pytest.raises(LockedPeriod):
        record(books, receipt(books))
    with pytest.raises(LockedPeriod):
        record(
            books,
            MovementLine(books["chair"], books["main"], Decimal("1"), MovementType.TRANSFER_IN),
        )
    nothing_written(books)
    record(books, receipt(books), date=DAY + dt.timedelta(days=1))  # after the lock: fine


def test_zero_quantity_is_refused(books: dict[str, Any]) -> None:
    with pytest.raises(InventoryError) as caught:
        record(books, receipt(books, "0"))
    assert caught.value.error_list[0].code == "inventory.movement.zero"
    nothing_written(books)


def test_the_costing_service_is_replaceable(books: dict[str, Any]) -> None:
    class Average:
        def receipt_cost(self, *args: Any) -> Decimal:
            return Decimal("7")

        def issue_cost(self, *args: Any) -> Decimal:
            return Decimal("6.123456")

    record(books, receipt(books))
    with using_costing_service(Average()):
        done = record(
            books,
            MovementLine(
                books["chair"],
                books["main"],
                Decimal("-3"),
                MovementType.ISSUE,
                contra_account=books["cogs"],
            ),
            receipt(books, "1", None),
        )
    assert [(m.unit_cost, m.total_cost) for m in done.movements] == [
        (Decimal("6.123456"), Decimal("-18.37")),
        (Decimal("7.000000"), Decimal("7.00")),
    ]
