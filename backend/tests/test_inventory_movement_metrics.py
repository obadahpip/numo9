"""H-10-T04 — cover, sell-through, turnover and DIO service.

Acceptance: fixture values match the spreadsheet — the figures below are worked by hand from the
fixture's daily closing stock (every unit at 5.00):

Chair at Main, 30 days to Oct 31 (Oct 2 … 31): closing 12 (Oct 2–4), 9, 7 (Oct 6–9), 2 (Oct
10–19), 1, 1, 0 (Oct 22–27), 10 (Oct 28–31) → Σ quantity-days 135, Σ value 675.00, average 22.50;
opening (Oct 1) 12, received 1 + 10 = 11, sold 12, COGS 60.00 → sell-through 12 ÷ 23 = 52.2 %,
turnover 60 ÷ 22.50 = 2.67, DIO 22.50 ÷ 60 × 30 = 11.3 days, cover 10 × 30 ÷ 12 = 25.0 days (20.8
over the 25 days without stock-outs). Lamp at the store (16 days of history): 4 sold of 10 →
40.0 %, cover 24.0, average 35.00, turnover 0.57, DIO 28.0. Table at Main never sold: cover none
("No recent sales"), sell-through 0.0 %, turnover 0.00, DIO none. Table at the store on
back-order: cover 0."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.analytics_movement import MovementQuery, MovementRow, analyse
from numo9.inventory.models import MovementType, StockMovement
from numo9.tenancy.context import org_context
from tests.movement_helpers import move, october_books, sale

pytestmark = pytest.mark.django_db
D = Decimal
R = MovementType.RECEIPT
OCT31 = dt.date(2026, 10, 31)


@pytest.fixture
def books() -> dict[str, Any]:
    return october_books()


def _rows(books: dict[str, Any], **kw: Any) -> dict[tuple[str, str], MovementRow]:
    items = {books[k].pk: k for k in ("chair", "table", "lamp")}
    places = {books[k].pk: k for k in ("main", "store")}
    return {
        (items[r.item_id], places[r.location_id]): r
        for r in analyse(books["org"], MovementQuery(OCT31, 30, **kw))
    }


def test_chair_and_lamp_match_the_spreadsheet(books: dict[str, Any]) -> None:
    rows = _rows(books)
    chair = rows[("chair", "main")]
    assert (chair.on_hand, chair.on_hand_value) == (D(10), D("50.00"))
    assert (chair.opening, chair.received, chair.sold) == (D(12), D(11), D(12))
    assert (chair.value_days, chair.average_value, chair.cogs) == (
        D("675.00"),
        D("22.50"),
        D("60.00"),
    )
    assert chair.sell_through == D("52.2")
    assert chair.turnover == D("2.67")
    assert chair.dio == D("11.3")
    assert chair.cover_days == D("25.0")
    assert (chair.last_sale, chair.last_receipt) == (dt.date(2026, 10, 22), dt.date(2026, 10, 28))
    lamp = rows[("lamp", "store")]
    assert (lamp.sell_through, lamp.cover_days, lamp.average_value) == (
        D("40.0"),
        D("24.0"),
        D("35.00"),
    )
    assert (lamp.turnover, lamp.dio) == (D("0.57"), D("28.0"))
    excluded = _rows(books, exclude_stockouts=True)[("chair", "main")]
    assert excluded.cover_days == D("20.8")  # 10 × 25 ÷ 12
    assert excluded.turnover == D("2.67")  # the value average always uses every day


def test_no_recent_sales_and_back_order(books: dict[str, Any]) -> None:
    move(books, dt.date(2026, 9, 1), ("table", "main", "5", R))
    with org_context(books["org"]):  # an issue beyond stock, as a back-order leaves it
        StockMovement(
            organisation=books["org"], item=books["table"], location=books["store"],
            date=dt.date(2026, 10, 30), type=MovementType.ISSUE, base_qty=D(-2),
        ).save()  # fmt: skip
    sale(books, "table", dt.date(2026, 10, 30), "2", where="store")
    rows = _rows(books)
    idle = rows[("table", "main")]
    assert idle.velocity.velocity == D("0.0000")
    assert idle.cover_days is None  # "No recent sales"
    assert (idle.sell_through, idle.turnover, idle.dio) == (D("0.0"), D("0.00"), None)
    assert idle.last_sale is None and idle.last_receipt == dt.date(2026, 9, 1)
    owed = rows[("table", "store")]
    assert (owed.on_hand, owed.back_order, owed.cover_days) == (D(-2), True, D("0.0"))
    assert owed.sell_through is None  # nothing was available
