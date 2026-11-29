"""D-09-T02 — sales overview aggregates (gap-06: tile counts = list counts).

Integration on the D-09 fixture (``sales_list_helpers``): every tile is the list tab of the same
key — its count is the number of rows the tab lists and its amount their total (what is owed for
Awaiting payment / Overdue); "Money coming in" is the K-03 aging engine's (same buckets and
figures as the aged receivables report, credits left out) and adds up to Awaiting payment; the top
customers owing and the quotes by status (the ``QuoteStatus`` enum).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.reports.aging import age_side
from numo9.sales.lists import SalesListQuery
from numo9.sales.models import Quote, QuoteStatus
from numo9.sales.overview import aging, quotes_by_status, tiles, top_owing
from numo9.tenancy.context import org_context
from tests.quote_helpers import quote
from tests.sales_list_helpers import NOW, TODAY, sales_list_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    with freeze_time(NOW):
        books = sales_list_books()
        quote(books, [("1", "100.00", "sales.ON.standard")], number="QU-0001")
        sent = quote(books, [("2", "100.00", "sales.ON.standard")], number="QU-0002")
        with org_context(books["org"]):
            Quote._base_manager.filter(pk=sent.pk).update(status=QuoteStatus.SENT)
        return books


@freeze_time(NOW)
def test_gap06_tile_counts_equal_list_counts(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        query = SalesListQuery(books["org"])
        shown = tiles(query)
        assert [t["key"] for t in shown] == [
            "draft",
            "awaiting_approval",
            "awaiting_payment",
            "overdue",
        ]
        for tile in shown:
            rows = list(query.rows(tile["key"]))
            assert len(rows) == tile["count"], tile["key"]
            field = "due" if tile["key"] in ("awaiting_payment", "overdue") else "current_total"
            assert sum((getattr(r, field) for r in rows), D("0")) == tile["amount"], tile["key"]
    assert {t["key"]: (t["count"], f"{t['amount']:.2f}") for t in shown} == {
        "draft": (2, "339.00"),
        "awaiting_approval": (1, "565.00"),
        "awaiting_payment": (5, "4825.00"),
        "overdue": (3, "2678.00"),
    }


@freeze_time(NOW)
def test_money_coming_in_is_the_k03_aging(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        query = SalesListQuery(books["org"])
        buckets = aging(query)
        report = age_side(books["org"], "receivables", TODAY)
        awaiting = query.tab_counts()["awaiting_payment"]["amount"]
    assert [(b["key"], b["count"], f"{b['amount']:.2f}") for b in buckets] == [
        ("current", 2, "2147.00"),  # due today (Toronto) and the revised invoice not yet due
        ("1_30", 1, "452.00"),
        ("31_60", 1, "2000.00"),
        ("61_90", 0, "0.00"),
        ("over_90", 1, "226.00"),
    ]
    assert [b["label"] for b in buckets][0] == "Current"
    assert sum((b["amount"] for b in buckets), D("0")) == awaiting
    # Same buckets as the aged receivables report: only its credits (Current, negative) differ.
    totals = report.totals()
    for bucket in buckets[1:]:
        assert totals[bucket["key"]] == bucket["amount"]


@freeze_time(NOW)
def test_top_owing_customers(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        owing = top_owing(SalesListQuery(books["org"]))
    assert [
        (r["name"], f"{r['owed']:.2f}", f"{r['overdue']:.2f}", r["invoices"]) for r in owing
    ] == [
        ("ON Customer Ltd", "3582.00", "2452.00", 3),
        ("Second Ontario Ltd", "1243.00", "226.00", 2),
    ]


@freeze_time(NOW)
def test_quotes_by_status(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        rows = quotes_by_status(SalesListQuery(books["org"]))
    assert [r["key"] for r in rows] == list(QuoteStatus.values)  # the same enum, in its order
    found = {r["key"]: (r["count"], f"{r['amount']:.2f}") for r in rows}
    assert found["draft"] == (1, "113.00")
    assert found["sent"] == (1, "226.00")
    assert found["accepted"] == (0, "0.00")
