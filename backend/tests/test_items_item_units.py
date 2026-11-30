"""H-02-T04 — an item's units: ``base_unit`` (required for tracked stock), ``purchase_unit``,
``sales_unit`` and ``quantity_precision``.

Acceptance: existing items get "each" (the migration gives every item without a base unit its
organisation's "ea"); a new item takes "ea" when no base unit is given; tracked stock can't be
without one (model and database); units belong to the organisation; precision is 0–6 (4 default).
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, transaction

from numo9.items.models import Item, ItemsError, Unit
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def unit_of(org: Organisation, code: str) -> Unit:
    with org_context(org):
        found: Unit = Unit.objects.get(code=code, deleted_at__isnull=True)
        return found


def make(org: Organisation, code: str, **fields: Any) -> Item:
    with org_context(org):
        item = Item(organisation=org, code=code, name=f"Item {code}", **fields)
        item.save()
        return item


def codes_of(error: ItemsError, field: str) -> list[str]:
    return [str(e.code) for e in error.error_dict[field]]


# ---- acceptance: existing items get "each" -----------------------------------------------------


def test_the_migration_gives_existing_items_each(org: Organisation) -> None:
    other = Organisation.objects.create(name="Birch Bakery Co.")
    chair, table = make(org, "CH-1"), make(org, "TB-1")
    bread = make(other, "BR-1")
    # As before the migration: no base unit (untracked items, so the database check allows it).
    Item._base_manager.filter(pk__in=[chair.pk, table.pk, bread.pk]).update(base_unit=None)
    migration = import_module("numo9.items.migrations.0009_item_units")
    migration.existing_items_get_each(apps, None)
    with org_context(org):
        assert set(
            Item.objects.filter(pk__in=[chair.pk, table.pk]).values_list(
                "base_unit__code", flat=True
            )
        ) == {"ea"}
    with org_context(other):
        assert Item.objects.get(pk=bread.pk).base_unit_id == unit_of(other, "ea").pk


def test_the_migration_seeds_units_for_an_organisation_without_each(org: Organisation) -> None:
    chair = make(org, "CH-1")
    Item._base_manager.filter(pk=chair.pk).update(base_unit=None)
    each = unit_of(org, "ea")
    # Make "ea" unusable: the migration seeds a live one again.
    Unit._base_manager.filter(pk=each.pk).update(deleted_at="2026-01-01T00:00:00Z")
    import_module("numo9.items.migrations.0009_item_units").existing_items_get_each(apps, None)
    with org_context(org):
        chair.refresh_from_db()
        assert chair.base_unit is not None
        assert chair.base_unit.code == "ea"
        assert chair.base_unit_id != each.pk


# ---- defaults and rules -------------------------------------------------------------------------


def test_a_new_item_is_held_in_each_with_four_decimals(org: Organisation) -> None:
    item = make(org, "CH-1")
    assert item.base_unit_id == unit_of(org, "ea").pk
    assert item.purchase_unit_id is None
    assert item.sales_unit_id is None
    assert item.quantity_precision == 4


def test_units_and_precision_are_kept(org: Organisation) -> None:
    box, kg = unit_of(org, "box"), unit_of(org, "kg")
    item = make(
        org,
        "FL-1",
        base_unit=kg,
        purchase_unit=box,
        sales_unit=kg,
        quantity_precision=3,
    )
    with org_context(org):
        item = Item.objects.get(pk=item.pk)
    assert (item.base_unit, item.purchase_unit, item.sales_unit) == (kg, box, kg)
    assert item.quantity_precision == 3


def test_tracked_stock_needs_a_base_unit(org: Organisation) -> None:
    with org_context(org):
        item = Item(organisation=org, code="CH-1", name="Chair", type="tracked")
        item.save()  # takes "ea"
        item.base_unit = None
        with pytest.raises(ItemsError) as refused:
            item.save()
    assert codes_of(refused.value, "base_unit") == ["inventory.item.base_unit_required"]
    # Untracked goods and services may be without one.
    service = make(org, "SV-1", type="service")
    service.base_unit = None
    with org_context(org):
        service.save()


def test_the_database_refuses_tracked_stock_without_a_base_unit(org: Organisation) -> None:
    item = make(org, "CH-1", type="tracked")
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Item._base_manager.filter(pk=item.pk).update(base_unit=None)


@pytest.mark.parametrize("precision", [-1, 7])
def test_precision_is_zero_to_six(org: Organisation, precision: int) -> None:
    with org_context(org), pytest.raises(ItemsError) as refused:
        Item(organisation=org, code="CH-1", name="Chair", quantity_precision=precision).save()
    assert codes_of(refused.value, "quantity_precision") == ["inventory.item.quantity_precision"]


def test_the_database_caps_precision_at_six(org: Organisation) -> None:
    item = make(org, "CH-1")
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Item._base_manager.filter(pk=item.pk).update(quantity_precision=7)


def test_units_belong_to_the_organisation(org: Organisation) -> None:
    other = Organisation.objects.create(name="Birch Bakery Co.")
    foreign = unit_of(other, "box")
    with org_context(org), pytest.raises(ItemsError) as refused:
        Item(organisation=org, code="CH-1", name="Chair", sales_unit=foreign).save()
    assert codes_of(refused.value, "sales_unit") == ["inventory.item.sales_unit"]


def test_a_removed_unit_cant_be_picked(org: Organisation) -> None:
    pallet = None
    with org_context(org):
        pallet = Unit(organisation=org, code="plt", name_i18n={"en-ca": "Pallet"})
        pallet.save()
        Unit._base_manager.filter(pk=pallet.pk).update(deleted_at="2026-01-01T00:00:00Z")
        pallet.refresh_from_db()
        with pytest.raises(ItemsError) as refused:
            Item(organisation=org, code="CH-1", name="Chair", purchase_unit=pallet).save()
    assert codes_of(refused.value, "purchase_unit") == ["inventory.item.purchase_unit"]
