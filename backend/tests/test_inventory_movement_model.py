"""H-04-T02 — the StockMovement model: append-only at the database (django-pgtrigger refuses
UPDATE and DELETE), signed base quantity never zero, total cost with the quantity's sign, one
reversal per movement, nullable batch / serial references."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction

from numo9.inventory.models import InventoryError, MovementType, StockMovement
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import location, tracked_item

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 20)


@pytest.fixture
def books() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    return {"org": org, "item": tracked_item(org), "main": location(org, "MAIN", "Main Warehouse")}


def movement(books: dict[str, Any], qty: str = "10", total: str = "50.00", **extra: Any) -> Any:
    with org_context(books["org"]):
        made = StockMovement(
            organisation=books["org"],
            item=books["item"],
            location=books["main"],
            date=DAY,
            type=extra.pop("type", MovementType.RECEIPT),
            base_qty=Decimal(qty),
            unit_cost=Decimal("5"),
            total_cost=Decimal(total),
            source_type="tests.source",
            source_id="1",
            **extra,
        )
        made.save()
        return made


def test_movement_is_recorded_with_its_fields(books: dict[str, Any]) -> None:
    made = movement(books)
    with org_context(books["org"]):
        row = StockMovement.objects.get(pk=made.pk)
    assert (row.base_qty, row.unit_cost, row.total_cost, row.type) == (
        Decimal("10.000000"),
        Decimal("5.000000"),
        Decimal("50.00"),
        "receipt",
    )
    assert row.batch_ref is None and row.serial_ref is None and row.journal_entry_id is None
    assert not row.is_reversal


def test_update_raises_at_database_level(books: dict[str, Any]) -> None:
    made = movement(books)
    with org_context(books["org"]):
        with pytest.raises(DatabaseError, match="Cannot update or delete"), transaction.atomic():
            StockMovement._base_manager.filter(pk=made.pk).update(base_qty=Decimal("11"))
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                "UPDATE inventory_stockmovement SET total_cost = 0 WHERE id = %s", [made.pk]
            )
        assert StockMovement.objects.get(pk=made.pk).base_qty == Decimal("10")


def test_delete_raises_at_database_level(books: dict[str, Any]) -> None:
    made = movement(books)
    with org_context(books["org"]):
        with pytest.raises(DatabaseError), transaction.atomic():
            StockMovement._base_manager.filter(pk=made.pk).delete()
        assert StockMovement.objects.filter(pk=made.pk).exists()


def test_saving_an_existing_movement_is_refused(books: dict[str, Any]) -> None:
    made = movement(books)
    made.description = "edited"
    with org_context(books["org"]), pytest.raises(InventoryError) as caught:
        made.save()
    assert caught.value.error_list[0].code == "inventory.movement.append_only"


@pytest.mark.parametrize(
    ("qty", "total"),
    [("0", "0.00"), ("5", "-1.00"), ("-5", "1.00")],
    ids=["zero-qty", "in-with-negative-cost", "out-with-positive-cost"],
)
def test_quantity_and_cost_checks(books: dict[str, Any], qty: str, total: str) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        movement(books, qty, total)


def test_one_reversal_per_movement(books: dict[str, Any]) -> None:
    made = movement(books)
    reversal = movement(books, "-10", "-50.00", reversal_of=made)
    assert reversal.is_reversal
    with org_context(books["org"]):
        assert StockMovement.objects.get(pk=made.pk).reversed_by == reversal
    with pytest.raises(IntegrityError), transaction.atomic():
        movement(books, "-10", "-50.00", reversal_of=made)
