"""H-10-T03 — velocity & σ service (window 30 / 90 / 180 / 365, stock-out exclusion option).

Acceptance: fixture velocity correct to 4 dp — Σ net quantity (credit notes subtract, one without
a location counts at the default location) ÷ the window's days, or ÷ the days with stock (or a
sale) when stock-out days are excluded; σ = STDEV.S of the daily net quantity; a pair with less
history than the window counts only its days and is flagged; another organisation's sales never
count."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.analytics_models import FactKind
from numo9.inventory.analytics_movement import MovementError, MovementQuery, velocities
from numo9.inventory.models import MovementType
from numo9.tenancy.models import Organisation
from tests.contact_helpers import contact
from tests.inventory_helpers import location, tracked_item
from tests.movement_helpers import move, movement_books, sale, sell

pytestmark = pytest.mark.django_db
D = Decimal
R, I = MovementType.RECEIPT, MovementType.ISSUE  # noqa: E741


def oct_(day: int) -> dt.date:
    return dt.date(2026, 10, day)


@pytest.fixture
def books() -> dict[str, Any]:
    """Chair at Main: 12 received Sep 1; sold 3, 2, 5, 1 (Oct 5, 6, 10, 20), a credit note −1
    without a return on Oct 21, 1 returned to stock and 3 sold on Oct 22 (back to 0), out of
    stock Oct 23 … 27, 10 received Oct 28. Lamp at the store: first received Oct 16, 4 sold Oct 20.
    """
    books = movement_books()
    move(books, dt.date(2026, 9, 1), ("chair", "main", "12", R))
    for day, qty in ((5, "3"), (6, "2"), (10, "5"), (20, "1")):
        sell(books, "chair", "main", oct_(day), qty)
    sale(books, "chair", oct_(21), "-1", where=None, kind=FactKind.CREDIT_NOTE)
    move(books, oct_(22), ("chair", "main", "1", R))
    sell(books, "chair", "main", oct_(22), "2")  # on hand 12 − 11 + 1 − 2 = 0
    move(books, oct_(28), ("chair", "main", "10", R))
    move(books, oct_(16), ("lamp", "store", "10", R))
    sell(books, "lamp", "store", oct_(20), "4")
    return books


def _pair(books: dict[str, Any], query: MovementQuery, item: str, where: str) -> Any:
    found = velocities(books["org"], query)
    return found[(books[item].pk, books[where].pk)]


def test_velocity_and_sigma_over_30_days(books: dict[str, Any]) -> None:
    chair = _pair(books, MovementQuery(oct_(31), 30), "chair", "main")
    # Daily net: 3, 2, 5, 1, −1, 2 and 24 days without sales → Σ 12, Σ² 44.
    assert (chair.sold, chair.sum_squares, chair.history_days) == (D(12), D(44), 30)
    assert chair.velocity == D("0.4000")
    assert chair.sigma == D("1.1626")  # √((44 − 12²/30) / 29) = √1.351724…
    assert chair.stockout_days == 5  # Oct 23 … 27: closing 0 and no sale (Oct 22 sold out)
    assert not chair.insufficient_history


def test_stock_out_days_excluded(books: dict[str, Any]) -> None:
    chair = _pair(books, MovementQuery(oct_(31), 30, exclude_stockouts=True), "chair", "main")
    assert chair.days == 25
    assert chair.velocity == D("0.4800")  # 12 ÷ 25
    assert chair.sigma == D("1.2623")  # √((44 − 12²/25) / 24) = √1.593333…


def test_new_pair_counts_only_its_days(books: dict[str, Any]) -> None:
    lamp = _pair(books, MovementQuery(oct_(31), 30), "lamp", "store")
    assert lamp.first_date == oct_(16)
    assert (lamp.history_days, lamp.insufficient_history) == (16, True)
    assert lamp.velocity == D("0.2500")  # 4 ÷ 16
    assert lamp.sigma == D("1.0000")  # √((16 − 16/16) / 15)


def test_longer_windows_and_the_window_end(books: dict[str, Any]) -> None:
    # 90 days to Oct 31 start Aug 3: the chair's history starts Sep 1 → 61 days.
    chair = _pair(books, MovementQuery(oct_(31), 90), "chair", "main")
    assert (chair.history_days, chair.insufficient_history) == (61, True)
    assert chair.velocity == D("0.1967")  # 12 ÷ 61 = 0.196721…
    # A window ending Oct 15 sees 10 of the units.
    early = _pair(books, MovementQuery(oct_(15), 30), "chair", "main")
    assert (early.sold, early.history_days) == (D(10), 30)
    assert early.velocity == D("0.3333")
    with pytest.raises(MovementError):
        MovementQuery(oct_(31), 45)


def test_location_filter_and_other_organisations(books: dict[str, Any]) -> None:
    only_store = velocities(
        books["org"], MovementQuery(oct_(31), 30, location_id=books["store"].pk)
    )
    assert set(only_store) == {(books["lamp"].pk, books["store"].pk)}
    other = Organisation.objects.create(name="Birch Holdings Inc.")
    theirs = {"org": other, "chair": tracked_item(other), "main": location(other, "M", "Main"),
              "customer": contact(other, "Birch Café")}  # fmt: skip
    sale(theirs, "chair", oct_(12), "50")
    mine = velocities(books["org"], MovementQuery(oct_(31), 30))
    assert set(mine) == {
        (books["chair"].pk, books["main"].pk),
        (books["lamp"].pk, books["store"].pk),
    }
    assert mine[(books["chair"].pk, books["main"].pk)].sold == D(12)
