"""H-09-T06 — ranking query service: by quantity, revenue and margin with filters, the
comparison period and the rank movement, in one SQL statement with window functions.

Acceptance: the fixture ranking matches the expected order for every metric and filter; margin
rankings leave out items without cost (margin n/a); ties order by item code; the comparison period
gives the rank movement (▲ / ▼ / new)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.analytics_rankings import RankingError, RankingQuery, rankings
from tests.analytics_helpers import NOV, ranking_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(scope="module")
def books(django_db_setup: Any, django_db_blocker: Any) -> Any:
    """Built once for the module and rolled back at the end."""
    from django.db import transaction

    with django_db_blocker.unblock():
        atomic = transaction.atomic()
        atomic.__enter__()
        try:
            yield ranking_books()
        finally:
            transaction.set_rollback(True)
            atomic.__exit__(None, None, None)


def ranked(books: dict[str, Any], metric: str = "revenue", **filters: Any) -> list[tuple[Any, ...]]:
    result = rankings(books["org"], RankingQuery(*NOV, metric=metric, **filters))
    return [(r.code, r.rank, r.movement, r.value(metric)) for r in result.rows]


def test_revenue_ranking_with_movement(books: dict[str, Any]) -> None:
    assert ranked(books) == [
        ("CH-100", 1, 1, D("500.00")),  # October 2nd
        ("INST", 2, 2, D("200.00")),  # October 4th
        ("TB-200", 3, 0, D("150.00")),  # 300 − 150 credited
        ("PT-500", 4, None, D("100.00")),  # new
        ("LMP-30", 5, -4, D("90.00")),  # October 1st
    ]


def test_quantity_ranking(books: dict[str, Any]) -> None:
    assert [(c, r, v) for c, r, _m, v in ranked(books, "qty")] == [
        ("CH-100", 1, D("25")),
        ("PT-500", 2, D("10")),
        ("INST", 3, D("4")),
        ("LMP-30", 4, D("3")),
        ("TB-200", 5, D("1")),
    ]


def test_margin_rankings_leave_out_items_without_cost(books: dict[str, Any]) -> None:
    assert ranked(books, "margin") == [
        ("CH-100", 1, 1, D("375.00")),
        ("TB-200", 2, 1, D("110.00")),
        ("LMP-30", 3, -2, D("54.00")),
    ]
    assert ranked(books, "margin_pct") == [
        ("CH-100", 1, 0, D("75.0")),
        ("TB-200", 2, 0, D("73.3")),
        ("LMP-30", 3, 0, D("60.0")),
    ]
    rows = {r.code: r for r in rankings(books["org"], RankingQuery(*NOV)).rows}
    assert rows["INST"].margin is None and rows["INST"].margin_pct is None  # n/a
    assert rows["INST"].cogs is None and rows["CH-100"].cogs == D("125.00")


def test_totals_top_and_bottom(books: dict[str, Any]) -> None:
    result = rankings(books["org"], RankingQuery(*NOV))
    assert result.totals == {
        "items": 5,
        "qty": D("43"),
        "revenue": D("1040.00"),
        "cogs": D("201.00"),
    }
    assert [r.code for r in result.top(2)] == ["CH-100", "INST"]
    assert [r.code for r in result.bottom(2)] == ["LMP-30", "PT-500"]
    assert [r.cumulative_revenue for r in result.rows] == [
        D("500.00"), D("700.00"), D("850.00"), D("950.00"), D("1040.00")
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({"customer": "BC"}, ["CH-100", "PT-500", "LMP-30"]),  # 100 = 100: ties by code
        ({"price_list": True}, ["CH-100", "PT-500", "LMP-30"]),
        ({"category": True}, ["CH-100", "TB-200"]),
        ({"location": True}, ["CH-100", "TB-200", "LMP-30"]),  # tracked: from the main location
        ({"item_type": "service"}, ["INST"]),
    ],
    ids=["customer", "price-list", "category", "location", "item-type"],
)
def test_filters(books: dict[str, Any], filters: dict[str, Any], expected: list[str]) -> None:
    given: dict[str, Any] = {}
    if "customer" in filters:
        given["customer_id"] = books["customers"][filters["customer"]].pk
    if "price_list" in filters:
        given["price_list_id"] = books["wholesale"].pk
    if "category" in filters:
        given["category_id"] = books["furniture"].pk
    if "location" in filters:
        given["location_id"] = books["main"].pk
    if "item_type" in filters:
        given["item_type"] = filters["item_type"]
    assert [code for code, *_ in ranked(books, **given)] == expected


def test_sub_categories_are_included(books: dict[str, Any]) -> None:
    from numo9.items.models import ItemCategory
    from numo9.tenancy.context import org_context

    with org_context(books["org"]):
        top = ItemCategory(organisation=books["org"], name="Home")
        top.save()
        books["furniture"].parent = top
        books["furniture"].save()
    assert [c for c, *_ in ranked(books, category_id=top.pk)] == ["CH-100", "TB-200"]


def test_comparison_period_and_refusals() -> None:
    query = RankingQuery(dt.date(2026, 11, 1), dt.date(2026, 11, 30))
    assert query.previous == (dt.date(2026, 10, 2), dt.date(2026, 10, 31))
    with pytest.raises(RankingError):
        RankingQuery(dt.date(2026, 11, 30), dt.date(2026, 11, 1))
    with pytest.raises(RankingError):
        RankingQuery(*NOV, metric="profit")


def test_an_empty_period_ranks_nothing(books: dict[str, Any]) -> None:
    result = rankings(books["org"], RankingQuery(dt.date(2025, 1, 1), dt.date(2025, 1, 31)))
    assert result.rows == [] and result.totals["items"] == 0
