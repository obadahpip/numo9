"""H-06-T03 — ``Batch`` (item, number, manufacture / expiry dates; unique per item) and
``BatchLevel`` (batch, location, quantity ≥ 0).

Acceptance: the migration applies (row-level security on both tables); a batch number is unique
per item and may repeat on another item; expiry not before manufacture; one level per batch and
location; a level never goes below zero (database check); the expiry chip state (expired / soon
within 30 days / ok)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.inventory.models import Batch, BatchLevel
from numo9.items.models import Item, TrackingMode
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books
from tests.inventory_helpers import tracked_item

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = stock_books()
    with org_context(books["org"]):
        Item._base_manager.filter(pk=books["chair"].pk).update(tracking_mode=TrackingMode.BATCH)
    return books


def batch(books: dict[str, Any], number: str, item: Any = None, **dates: Any) -> Batch:
    with org_context(books["org"]):
        made = Batch(organisation=books["org"], item=item or books["chair"], number=number, **dates)
        made.save()
        return made


@pytest.mark.parametrize("table", ["inventory_batch", "inventory_batchlevel"])
def test_tables_have_row_level_security(table: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT relrowsecurity FROM pg_class WHERE relname = %s", [table])
        assert cursor.fetchone() == (True,)


def test_number_unique_per_item_not_across_items(books: dict[str, Any]) -> None:
    batch(books, "L-2311", mfg_date=dt.date(2026, 6, 20), expiry_date=dt.date(2026, 12, 20))
    stain = tracked_item(books["org"], "PT-500", name="Wood stain")
    batch(books, "L-2311", item=stain)  # same number, another item: allowed
    with transaction.atomic(), pytest.raises(IntegrityError):
        batch(books, "L-2311")


def test_expiry_not_before_manufacture(books: dict[str, Any]) -> None:
    with transaction.atomic(), pytest.raises(IntegrityError):
        batch(books, "L-1", mfg_date=dt.date(2026, 6, 20), expiry_date=dt.date(2026, 6, 19))
    with transaction.atomic(), pytest.raises(IntegrityError):
        batch(books, "")
    assert batch(books, "L-2", expiry_date=dt.date(2026, 6, 19)).mfg_date is None


def test_level_one_per_location_never_negative(books: dict[str, Any]) -> None:
    lot = batch(books, "L-2311")
    org = books["org"]
    with org_context(org):
        common = {"organisation": org, "batch": lot, "item": books["chair"]}
        BatchLevel(**common, location=books["main"], qty=Decimal("14")).save()
        BatchLevel(**common, location=books["store"], qty=Decimal("6")).save()
        with transaction.atomic(), pytest.raises(IntegrityError):
            BatchLevel(**common, location=books["main"], qty=Decimal("1")).save()
        with transaction.atomic(), pytest.raises(IntegrityError):
            BatchLevel._base_manager.filter(batch=lot, location=books["main"]).update(
                qty=Decimal("-1")
            )
        assert sorted(lot.levels.values_list("qty", flat=True)) == [Decimal("6"), Decimal("14")]


def test_expiry_state_for_the_chips(books: dict[str, Any]) -> None:
    today = dt.date(2026, 12, 2)
    assert batch(books, "A", expiry_date=dt.date(2026, 12, 1)).expiry_state(today) == "expired"
    assert batch(books, "B", expiry_date=today).expiry_state(today) == "soon"
    assert batch(books, "C", expiry_date=dt.date(2027, 1, 1)).expiry_state(today) == "soon"
    assert batch(books, "D", expiry_date=dt.date(2027, 1, 2)).expiry_state(today) == "ok"
    assert batch(books, "E").expiry_state(today) == "ok"
