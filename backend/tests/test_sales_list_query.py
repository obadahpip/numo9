"""D-09-T01 — ``SalesListQuery``: tabs, counts, filters and sorting on current revisions.

Acceptance: the count of every tab is right on the fixture (``sales_list_helpers``) — Overdue is
"due before today in the organisation's time zone with an amount due above zero", the revised
invoice counts once at its current revision's total, voided invoices only show in All with "Show
voided", a deleted draft never shows; every tab's rows are exactly as many as its count.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.sales.lists import (
    TABS,
    ListQueryError,
    SalesListFilters,
    SalesListQuery,
    parse_sort,
)
from numo9.tenancy.context import org_context
from tests.sales_list_helpers import EXPECTED_TABS, NOW, TODAY, sales_list_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    with freeze_time(NOW):
        return sales_list_books()


@freeze_time(NOW)
def test_tab_counts_on_the_fixture(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        query = SalesListQuery(books["org"])
        assert query.today == TODAY  # Toronto, not UTC
        counts = query.tab_counts()
        assert {tab: (c["count"], f"{c['amount']:.2f}") for tab, c in counts.items()} == (
            EXPECTED_TABS
        )
        for tab in TABS:  # every tab lists exactly as many rows as it counts
            assert query.rows(tab).count() == counts[tab]["count"], tab
        voided = query.tab_counts(show_voided=True)["all"]
        assert (voided["count"], voided["amount"]) == (10, Decimal("7006.00"))
        assert query.rows("all", show_voided=True).count() == 10


@freeze_time(NOW)
def test_current_revision_and_amount_due(books: dict[str, Any]) -> None:
    found = books["invoices"]
    with org_context(books["org"]):
        rows = {r.pk: r for r in SalesListQuery(books["org"]).rows("awaiting_payment")}
    p5 = rows[found["p5"].pk]
    assert p5.current_revision.number_display.endswith("-1")
    assert (p5.current_total, p5.due) == (Decimal("1017.00"), Decimal("1017.00"))
    assert rows[found["p3"].pk].due == Decimal("2000.00")  # partly paid
    assert rows[found["p4"].pk].due == Decimal("226.00")  # credit note applied
    with org_context(books["org"]):
        hit = SalesListQuery(books["org"]).rows(
            "all", SalesListFilters(q=p5.current_revision.number_display)
        )
        assert [r.pk for r in hit] == [p5.pk]


@freeze_time(NOW)
def test_overdue_uses_the_organisation_today(books: dict[str, Any]) -> None:
    found = books["invoices"]
    with org_context(books["org"]):
        overdue = {r.pk for r in SalesListQuery(books["org"]).rows("overdue")}
    assert overdue == {found["p2"].pk, found["p3"].pk, found["p4"].pk}
    assert found["p1"].pk not in overdue  # due "today" in Toronto (already 1 Oct in UTC)


@freeze_time(NOW)
def test_filters_narrow_rows_never_the_counts(books: dict[str, Any]) -> None:
    second = books["customers"]["ON2"]
    with org_context(books["org"]):
        query = SalesListQuery(books["org"])
        mine = query.rows("awaiting_payment", SalesListFilters(customer=str(second.public_id)))
        assert {r.contact_id for r in mine} == {second.pk} and mine.count() == 2
        assert query.rows("all", SalesListFilters(q="1130")).count() == 1
        assert query.rows("all", SalesListFilters(amount_min=Decimal("1000"))).count() == 3
        assert query.rows("all", SalesListFilters(statuses=("draft",))).count() == 2
        dated = query.rows("all", SalesListFilters(due_to=TODAY))
        assert all(r.due_date is not None and r.due_date <= TODAY for r in dated)
        assert query.tab_counts()["awaiting_payment"]["count"] == 5
        notes = query.rows("credit_notes", SalesListFilters(q=books["invoices"]["note"].number))
        assert notes.count() == 1


@freeze_time(NOW)
def test_sorting(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        query = SalesListQuery(books["org"])
        owed = [r.due for r in query.rows("awaiting_payment", sort=parse_sort("-amount_due"))]
        assert owed == sorted(owed, reverse=True)
        names = [
            r.contact.display_name for r in query.rows("all", sort=parse_sort("customer,-total"))
        ]
        assert names == sorted(names)
        by_date = [r.date for r in query.rows("all")]  # default: newest first
        assert by_date == sorted(by_date, reverse=True)
        count, first = query.page("all", page=1, page_size=4)
        _count, second = query.page("all", page=2, page_size=4)
        _count, third = query.page("all", page=3, page_size=4)
        seen = [r.pk for r in first + second + third]
        assert count == 9 and len(seen) == len(set(seen)) == 9  # no overlap between pages
    with pytest.raises(ListQueryError) as refused:
        parse_sort("colour")
    assert refused.value.code == "sales.list.bad_sort"
    with org_context(books["org"]), pytest.raises(ListQueryError) as bad_tab:
        SalesListQuery(books["org"]).rows("later")
    assert bad_tab.value.code == "sales.list.bad_tab"
