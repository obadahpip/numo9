"""H-04-T11 — posting adjustments and transfers: an adjustment moves stock at its location and
posts Dr/Cr Inventory against its reason's account; a transfer is a paired out / in in one
transaction and nets to 0 quantity overall (no journal: one inventory account); drafts only,
reason and lines required, gap-free numbers, source checked like an issue, GL lock date."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.documents import post_adjustment, post_transfer
from numo9.inventory.models import (
    AdjustmentReason,
    InventoryError,
    StockAdjustment,
    StockAdjustmentLine,
    StockLevel,
    StockMovement,
    StockTransfer,
    StockTransferLine,
)
from numo9.inventory.reasons import ensure_reasons
from numo9.inventory.stock import InsufficientStock
from numo9.orgsettings.locks import LockedPeriod
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from tests.inventory_books import balance, stock_books
from tests.inventory_helpers import box_of

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 20)
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = stock_books()
    ensure_reasons(books["org"])
    with org_context(books["org"]):
        books["reasons"] = {r.code: r for r in AdjustmentReason.objects.all()}
    return books


def adjustment(
    books: dict[str, Any], *lines: tuple[str, str | None], reason: str | None = "count", **kw: Any
) -> StockAdjustment:
    org = books["org"]
    with org_context(org):
        made = StockAdjustment(
            organisation=org,
            date=kw.get("date", DAY),
            location=books[kw.get("where", "main")],
            reason=books["reasons"][reason] if reason else None,
        )
        made.save()
        for position, (qty, cost) in enumerate(lines):
            StockAdjustmentLine(
                organisation=org,
                adjustment=made,
                position=position,
                item=kw.get("item", books["chair"]),
                entered_unit=kw.get("unit"),
                quantity=D(qty),
                unit_cost=D(cost) if cost else None,
            ).save()
        return made


def transfer(
    books: dict[str, Any], *qtys: str, source: str = "main", target: str = "store"
) -> StockTransfer:
    org = books["org"]
    with org_context(org):
        made = StockTransfer(
            organisation=org, date=DAY, from_location=books[source], to_location=books[target]
        )
        made.save()
        for position, qty in enumerate(qtys):
            StockTransferLine(
                organisation=org,
                transfer=made,
                position=position,
                item=books["chair"],
                quantity=D(qty),
            ).save()
        return made


def on_hand(books: dict[str, Any], where: str = "main") -> Decimal:
    with org_context(books["org"]):
        level = StockLevel.objects.filter(item=books["chair"], location=books[where]).first()
        return D(level.qty_on_hand) if level else D(0)


def test_opening_then_damage_adjustments_post_against_their_reasons(books: dict[str, Any]) -> None:
    opening = post_adjustment(adjustment(books, ("40", "6.00"), reason="opening"), books["owner"])
    assert (opening.status, opening.number) == ("posted", "ADJ-0001")
    assert opening.posted_by == books["owner"] and opening.journal_entry is not None
    assert on_hand(books) == 40
    suspense = books["reasons"]["opening"].account
    assert balance(books["inventory"], opening.journal_entry) == D("240.00")
    assert balance(suspense, opening.journal_entry) == D("-240.00")
    damage = post_adjustment(adjustment(books, ("-2", None), reason="damage"), books["owner"])
    assert damage.number == "ADJ-0002"
    assert on_hand(books) == 38
    expense = books["reasons"]["damage"].account
    assert expense.code == "5040"
    # 2 × 6.00: the moving average of the 40 @ 6.00 on hand (H-05; the H-04 stub said 5.00).
    assert balance(expense, damage.journal_entry) == D("12.00")
    with org_context(books["org"]):
        movement = StockMovement.objects.get(source_id=str(damage.public_id))
    assert (movement.type, movement.base_qty, movement.location_id) == (
        "adjustment",
        D("-2"),
        books["main"].pk,
    )


def test_adjustment_in_boxes_moves_base_units(books: dict[str, Any]) -> None:
    box = box_of(books["org"], books["chair"], "4")
    post_adjustment(adjustment(books, ("3", "20.00"), unit=box), books["owner"])
    assert on_hand(books) == 12


@pytest.mark.parametrize(
    ("lines", "reason", "code"),
    [
        ((("1", None),), None, "inventory.adjustment.reason"),
        ((), "count", "inventory.adjustment.empty"),
        ((("0", None),), "count", "inventory.adjustment.zero"),
    ],
)
def test_adjustment_refusals(books: dict[str, Any], lines: Any, reason: Any, code: str) -> None:
    made = adjustment(books, *lines, reason=reason)
    with pytest.raises(InventoryError) as caught:
        post_adjustment(made, books["owner"])
    first = caught.value.error_dict if hasattr(caught.value, "error_dict") else None
    codes = (
        [e.code for errors in first.values() for e in errors]
        if first
        else [e.code for e in caught.value.error_list]
    )
    assert code in codes
    with org_context(books["org"]):
        made.refresh_from_db()
    assert (made.status, made.number) == ("draft", "")


def test_posted_adjustment_cant_post_again(books: dict[str, Any]) -> None:
    made = post_adjustment(adjustment(books, ("5", "5")), books["owner"])
    with pytest.raises(InventoryError) as caught:
        post_adjustment(made, books["owner"])
    assert caught.value.error_list[0].code == "inventory.document.not_draft"


def test_transfer_nets_to_zero_and_posts_no_journal(books: dict[str, Any]) -> None:
    post_adjustment(adjustment(books, ("10", "5")), books["owner"])
    made = post_transfer(transfer(books, "6", "1"), books["owner"])
    assert (made.status, made.number) == ("posted", "TRF-0001")
    assert (on_hand(books), on_hand(books, "store")) == (D(3), D(7))
    with org_context(books["org"]):
        rows = list(StockMovement.objects.filter(source_id=str(made.public_id)))
    assert sum(m.base_qty for m in rows) == 0
    assert sorted(m.type for m in rows) == ["transfer_in"] * 2 + ["transfer_out"] * 2
    assert all(m.journal_entry_id is None for m in rows)
    assert sum(m.total_cost for m in rows) == 0


def test_transfer_checks_the_source_and_the_lock_date(books: dict[str, Any]) -> None:
    post_adjustment(adjustment(books, ("2", "5")), books["owner"])
    with pytest.raises(InsufficientStock):
        post_transfer(transfer(books, "3"), books["owner"])
    with org_context(books["org"]):
        LockDate(organisation=books["org"], module="gl", level="everyone", date=DAY).save()
    with pytest.raises(LockedPeriod):
        post_transfer(transfer(books, "1"), books["owner"])
    assert (on_hand(books), on_hand(books, "store")) == (D(2), D(0))
