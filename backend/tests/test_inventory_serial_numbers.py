"""H-06-T04 — ``SerialNumber`` (item, number, status in stock / issued / scrapped, location,
last movement); unique per item.

Acceptance: the migration applies (row-level security); a serial number is unique per item and
may repeat on another item (edge case "duplicate serial across items"); a serial is at one
location exactly while in stock and nowhere otherwise (database check); the status is one of the
three; the last movement is linked."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.inventory.models import SerialNumber, SerialStatus
from numo9.tenancy.context import org_context
from tests.costing_helpers import move
from tests.inventory_books import stock_books
from tests.inventory_helpers import tracked_item

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    return stock_books()


def serial(books: dict[str, Any], number: str, item: Any = None, **fields: Any) -> SerialNumber:
    values: dict[str, Any] = {"location": books["main"], **fields}
    with org_context(books["org"]):
        made = SerialNumber(
            organisation=books["org"], item=item or books["chair"], number=number, **values
        )
        made.save()
        return made


def test_table_has_row_level_security() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity FROM pg_class WHERE relname = 'inventory_serialnumber'"
        )
        assert cursor.fetchone() == (True,)


def test_unique_per_item_duplicates_across_items_allowed(books: dict[str, Any]) -> None:
    made = serial(books, "SN-001")
    assert (made.status, made.location) == (SerialStatus.IN_STOCK, books["main"])
    saw = tracked_item(books["org"], "SAW-9", name="Mitre saw")
    serial(books, "SN-001", item=saw)
    with transaction.atomic(), pytest.raises(IntegrityError):
        serial(books, "SN-001")


def test_one_location_exactly_while_in_stock(books: dict[str, Any]) -> None:
    with transaction.atomic(), pytest.raises(IntegrityError):
        serial(books, "SN-1", location=None)  # in stock nowhere
    with transaction.atomic(), pytest.raises(IntegrityError):
        serial(books, "SN-2", status=SerialStatus.ISSUED)  # issued yet at a location
    with transaction.atomic(), pytest.raises(IntegrityError):
        serial(books, "SN-3", status="lost", location=None)
    issued = serial(books, "SN-4", status=SerialStatus.ISSUED, location=None)
    scrapped = serial(books, "SN-5", status=SerialStatus.SCRAPPED, location=None)
    assert (issued.location, scrapped.location) == (None, None)


def test_last_movement_is_linked(books: dict[str, Any]) -> None:
    receipt = move(books, "1", "410.00")
    made = serial(books, "SN-9", last_movement=receipt)
    with org_context(books["org"]):
        found = SerialNumber.objects.select_related("last_movement").get(pk=made.pk)
    assert found.last_movement == receipt
    assert found.last_movement.base_qty == Decimal("1")
