"""H-07-T08 — stock aging report: buckets 0–30 / 31–90 / 91–180 / 181–365 / > 365 days, by cost
layer (FIFO) or by receipt date (moving average).

Fixture: chairs received 10 @ 5.00 on 1 Oct 2025, 10 @ 6.00 on 1 May 2026 and 5 @ 7.00 on 20 Nov
2026; 12 issued on 25 Nov 2026; run on 2 Dec 2026.

- Moving average: 13 on hand worth 75.40 (average 5.80 after the receipts) — the 5 of 20 Nov are
  0–30 days old, the other 8 come from 1 May (215 days, 181–365): 29.00 + 46.40 = 75.40.
- FIFO: the issue consumed 1 Oct's 10 and 2 of 1 May: the open layers are 8 @ 6.00 (181–365) and
  5 @ 7.00 (0–30): 48.00 + 35.00 = 83.00.

In both the total equals the valuation report's value; quantity measure and the bucket
boundaries are checked too."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.inventory.stock_reports import allocate, bucket_of, split_value
from numo9.reports.engine import registry
from tests.costing_helpers import use_method
from tests.inventory_books import stock_books
from tests.tracking_helpers import record

pytestmark = pytest.mark.django_db
D = Decimal
TODAY = dt.date(2026, 12, 2)


def receive_and_issue(books: dict[str, Any]) -> None:
    record(books, "chair", "10", cost="5.00", day=dt.date(2025, 10, 1))
    record(books, "chair", "10", cost="6.00", day=dt.date(2026, 5, 1))
    record(books, "chair", "5", cost="7.00", day=dt.date(2026, 11, 20))
    record(books, "chair", "-12", day=dt.date(2026, 11, 25))


def aging(books: dict[str, Any], **params: Any) -> Any:
    with freeze_time("2026-12-02 17:00:00+00:00"):
        return registry.get("stock_aging").run(books["org"], params)


def valuation(books: dict[str, Any]) -> Decimal:
    with freeze_time("2026-12-02 17:00:00+00:00"):
        result = registry.get("inventory_valuation").run(books["org"], {})
    value = result.totals[0].values[2]
    assert value is not None
    return value


def test_average_buckets_by_receipt_date() -> None:
    books = stock_books()
    receive_and_issue(books)
    result = aging(books)
    (row,) = result.rows
    assert row.label == "CH-100 · Oak dining chair"
    assert row.values == [D("29.00"), D(0), D(0), D("46.40"), D(0), D("75.40")]
    assert result.totals[0].values[5] == valuation(books) == D("75.40")
    quantities = aging(books, measure="quantity").rows[0].values
    assert quantities == [D(5), D(0), D(0), D(8), D(0), D(13)]
    # As at 1 Jun 2026: 20 on hand (10 of 1 Oct 2025: 243 days; 10 of 1 May: 31 days).
    june = aging(books, as_of=dt.date(2026, 6, 1), measure="quantity").rows[0].values
    assert june == [D(0), D(10), D(0), D(10), D(0), D(20)]


def test_fifo_buckets_by_cost_layer() -> None:
    books = stock_books()
    use_method(books, "fifo")
    receive_and_issue(books)
    result = aging(books)
    assert result.rows[0].values == [D("35.00"), D(0), D(0), D("48.00"), D(0), D("83.00")]
    assert result.totals[0].values[5] == valuation(books) == D("83.00")
    by_location = aging(books, group_by="location")
    assert [r.label for r in by_location.rows] == ["All locations (organisation-wide costing)"]
    # Filtered by a location, organisation-wide layers fall back to receipt dates.
    only_main = aging(books, location="MAIN")
    assert only_main.totals[0].values[5] == D("83.00")


def test_bucket_boundaries_and_helpers() -> None:
    assert [bucket_of(d) for d in (0, 30, 31, 90, 91, 180, 181, 365, 366, -3)] == [
        0,
        0,
        1,
        1,
        2,
        2,
        3,
        3,
        4,
        0,
    ]
    days = [dt.date(2026, 1, 1), dt.date(2026, 6, 1), dt.date(2026, 11, 1)]
    assert allocate(D(12), [(days[0], D(10)), (days[1], D(5)), (days[2], D(4))]) == [
        (days[2], D(4)),
        (days[1], D(5)),
        (days[0], D(3)),
    ]
    assert allocate(D(8), [(days[2], D(5))]) == [(days[2], D(5)), (days[2], D(3))]
    assert split_value(D("10.00"), [D(1), D(1), D(1)]) == [D("3.34"), D("3.33"), D("3.33")]
    assert sum(split_value(D("75.40"), [D(5), D(8)])) == D("75.40")
