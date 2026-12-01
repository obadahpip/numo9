"""H-05-T04 — ItemCost: the average-method state per item (and location under location costing).

The migration applies (the table exists with row-level security); one row per item and location,
one pooled row (no location) per item; costs never negative."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.inventory.models import ItemCost
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books
from tests.inventory_helpers import tracked_item

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    return stock_books()


def make(books: dict[str, Any], **kw: Any) -> ItemCost:
    row = ItemCost(organisation=books["org"], item=books["chair"], **kw)
    row.save()
    return row


def test_table_has_row_level_security() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT relrowsecurity FROM pg_class WHERE relname = 'inventory_itemcost'")
        assert cursor.fetchone() == (True,)


def test_state_rows_unique_per_scope(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        pooled = make(books, quantity=Decimal("20"), value=Decimal("1060"), avg_cost=Decimal("53"))
        main = make(books, location=books["main"])
        make(books, location=books["store"])
        assert (pooled.backorders, main.value, main.method) == ([], Decimal(0), "average")
        with pytest.raises(IntegrityError), transaction.atomic():
            make(books)
        with pytest.raises(IntegrityError), transaction.atomic():
            make(books, location=books["main"])
        other = tracked_item(books["org"], code="TB-200", name="Oak table")
        with pytest.raises(IntegrityError, match="costs_not_negative"), transaction.atomic():
            ItemCost(organisation=books["org"], item=other, avg_cost=Decimal("-1")).save()
        assert ItemCost.objects.filter(item=books["chair"]).count() == 3
