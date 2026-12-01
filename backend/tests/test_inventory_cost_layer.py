"""H-05-T05 — CostLayer: FIFO layers (item, location, receipt movement, qty in / remaining, cost).

The migration applies (row-level security); layers order oldest first; remaining never above
received nor negative; deleting the receipt's cache rows is the only cascade (movements are
append-only)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.inventory.models import CostLayer, MovementType
from numo9.inventory.movements import MovementLine, MovementService
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    return stock_books()


def test_table_has_row_level_security() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT relrowsecurity FROM pg_class WHERE relname = 'inventory_costlayer'")
        assert cursor.fetchone() == (True,)


def test_layers_link_receipts_and_order_oldest_first(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        done = MovementService.record(
            [
                MovementLine(
                    books["chair"],
                    books["main"],
                    Decimal("10"),
                    MovementType.RECEIPT,
                    unit_cost=Decimal("5"),
                    contra_account=books["grni"],
                )
            ],
            date=dt.date(2026, 11, 2),
            source_type="tests.source",
            source_id="S",
            user=books["owner"],
        )
        receipt = done.movements[0]
        common = {"organisation": org, "item": books["chair"], "location": books["main"]}
        later = CostLayer(
            **common, date=dt.date(2026, 11, 9), qty_in=Decimal(10), qty_remaining=Decimal(10)
        )
        later.save()
        first = CostLayer(
            **common,
            receipt_movement=receipt,
            date=dt.date(2026, 11, 2),
            qty_in=Decimal(10),
            qty_remaining=Decimal(6),
            unit_cost=Decimal(5),
            value_remaining=Decimal(30),
        )
        first.save()
        assert list(CostLayer.objects.filter(item=books["chair"])) == [first, later]
        assert list(receipt.cost_layers.all()) == [first]
        for remaining in ("11", "-1"):
            with pytest.raises(IntegrityError, match="remaining_within"), transaction.atomic():
                CostLayer(
                    **common, date=dt.date(2026, 11, 2), qty_in=10, qty_remaining=Decimal(remaining)
                ).save()
