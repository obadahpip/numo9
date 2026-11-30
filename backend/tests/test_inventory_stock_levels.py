"""H-03-T03 — ``StockLevel``: cached on hand, reserved and on order per item × location.

Acceptance: (item, location) is unique — enforced by the database; quantities keep six decimals
(an item's quantity precision after a unit conversion); reserved and on order never go below
zero; available = on hand − reserved; rows are scoped to their organisation (row-level
security); items and locations with stock levels can't be hard-deleted.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from numo9.inventory.locations import default_location
from numo9.inventory.models import QTY_PLACES, InventoryError, StockLevel
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import location, tracked_item
from tests.item_helpers import ordinary_role, raw_count, rls_flags

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def level(org: Organisation, **fields: object) -> StockLevel:
    with org_context(org):
        row = StockLevel(organisation=org, **fields)
        row.save()
        return row


# ---- acceptance: unique (item, location) -------------------------------------------------------


def test_one_row_per_item_and_location(org: Organisation) -> None:
    chair, main = tracked_item(org), default_location(org)
    level(org, item=chair, location=main, qty_on_hand=Decimal(5))
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        StockLevel._base_manager.bulk_create(
            [StockLevel(organisation=org, item=chair, location=main)]
        )
    store = location(org, "MTL", "Montréal Store")
    level(org, item=chair, location=store)  # another location is another row
    assert StockLevel._base_manager.filter(item=chair).count() == 2


def test_new_rows_start_at_zero_and_keep_six_decimals(org: Organisation) -> None:
    row = level(org, item=tracked_item(org), location=default_location(org))
    row.refresh_from_db()
    assert (row.qty_on_hand, row.qty_reserved, row.qty_on_order) == (Decimal(0),) * 3
    with org_context(org):
        row.qty_on_hand = Decimal("0.083333")  # 1 ea of a box of 12, in boxes
        row.qty_reserved = Decimal("1234567890.123456")
        row.save()
    row.refresh_from_db()
    assert row.qty_on_hand == Decimal("0.083333")
    assert row.qty_reserved == Decimal("1234567890.123456")
    assert -row.qty_on_hand.as_tuple().exponent == QTY_PLACES  # type: ignore[operator]


def test_available_is_on_hand_minus_reserved(org: Organisation) -> None:
    row = StockLevel(qty_on_hand=Decimal(10), qty_reserved=Decimal("3.5"))
    assert row.qty_available == Decimal("6.5")


@pytest.mark.parametrize("field", ["qty_reserved", "qty_on_order"])
def test_reserved_and_on_order_never_go_below_zero(org: Organisation, field: str) -> None:
    row = level(org, item=tracked_item(org), location=default_location(org))
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        StockLevel._base_manager.filter(pk=row.pk).update(**{field: Decimal(-1)})


def test_on_hand_may_be_negative_for_back_orders(org: Organisation) -> None:
    row = level(org, item=tracked_item(org), location=default_location(org))
    with org_context(org):
        StockLevel._base_manager.filter(pk=row.pk).update(qty_on_hand=Decimal(-2))
    row.refresh_from_db()
    assert row.qty_on_hand == -2


def test_item_and_location_must_belong_to_the_organisation(org: Organisation) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    with pytest.raises(InventoryError) as caught:
        level(org, item=tracked_item(other), location=default_location(org))
    assert [e.code for e in caught.value.error_dict["item"]] == ["inventory.stock.item"]
    with pytest.raises(InventoryError) as caught:
        level(org, item=tracked_item(org), location=default_location(other))
    assert [e.code for e in caught.value.error_dict["location"]] == ["inventory.stock.location"]


def test_items_and_locations_with_stock_levels_are_protected(org: Organisation) -> None:
    chair, main = tracked_item(org), default_location(org)
    level(org, item=chair, location=main)
    with org_context(org):
        with pytest.raises(ProtectedError), transaction.atomic():
            chair.delete()
        with pytest.raises(ProtectedError), transaction.atomic():
            main.delete()


# ---- isolation --------------------------------------------------------------------------------


def test_the_table_has_forced_row_level_security(org: Organisation) -> None:
    assert rls_flags("inventory_stocklevel") == (True, True)


def test_raw_sql_sees_only_the_active_organisations_levels(org: Organisation) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    level(org, item=tracked_item(org), location=default_location(org))
    level(other, item=tracked_item(other), location=default_location(other))
    level(other, item=tracked_item(other, "CH-200"), location=default_location(other))
    with org_context(org), ordinary_role():
        assert raw_count("inventory_stocklevel") == 1
    with org_context(other), ordinary_role():
        assert raw_count("inventory_stocklevel") == 2
