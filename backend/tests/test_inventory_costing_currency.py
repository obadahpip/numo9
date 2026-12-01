"""H-05 edge case — currency receipts: a goods receipt of a foreign-currency purchase order is
costed in the base currency at the R-02 rate of the receipt's date (the R-01 resolver), falling
back to the order's own rate when no rate is known; a bill without a PO at the bill's rate."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.currencies.models import FeedRate
from numo9.inventory.hooks import base_rate
from numo9.inventory.models import StockMovement
from numo9.purchases.receipts import receive
from numo9.tenancy.context import org_context
from tests.inventory_books import balance
from tests.test_inventory_grn_hook import books, ordered

pytestmark = pytest.mark.django_db
__all__ = ["books"]
GRN_DAY = dt.date(2026, 11, 18)


def foreign(books: dict[str, Any], rate: str) -> tuple[Any, Any]:
    order, line = ordered(books)
    with org_context(books["org"]):
        order.currency, order.exchange_rate = "USD", Decimal(rate)
        order.save(update_fields=["currency", "exchange_rate"])
    return order, line


def test_receipt_costed_at_the_rate_of_the_receipt_date(books: dict[str, Any]) -> None:
    FeedRate.objects.create(date=GRN_DAY, currency="USD", rate=Decimal("1.35"))
    order, line = foreign(books, "1.30")
    receive(order, books["owner"], [(line, Decimal("6"))], date=GRN_DAY)
    with org_context(books["org"]):
        [movement] = StockMovement.objects.all()
    assert (movement.unit_cost, movement.total_cost) == (Decimal("6.750000"), Decimal("40.50"))
    assert balance(books["grni"]) == Decimal("-40.50")


def test_rate_falls_back_to_the_order_rate(books: dict[str, Any]) -> None:
    order, _line = foreign(books, "1.30")
    with org_context(books["org"]):
        assert base_rate(books["org"], order, dt.date(1999, 1, 4)) == Decimal("1.30")
        order.currency = "CAD"
        assert base_rate(books["org"], order, GRN_DAY) == 1
