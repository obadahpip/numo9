"""H-02-T03 — ``UnitConversion``: 1 *from* = factor *to*, for one item or global (item empty),
factor Decimal(18, 6) above zero.

Acceptance: a zero or negative factor is rejected — by the model with a plain message and by the
database check. Also: the two units differ and belong to the organisation; a pair is defined once
per item (or once globally); a global conversion stays inside one dimension while an item
conversion may cross (1 bag = 25 kg); the global conversions for physical units are seeded with
the units; conversions are scoped to their organisation (row-level security).
"""

from __future__ import annotations

from decimal import Decimal
from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from numo9.audit.models import AuditEvent
from numo9.items.models import (
    DEFAULT_CONVERSIONS,
    Item,
    ItemsError,
    Unit,
    UnitConversion,
    UnitDimension,
    seed_unit_conversions,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import ordinary_role, raw_count, rls_flags

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def chair(org: Organisation) -> Item:
    with org_context(org):
        made = Item(organisation=org, code="CH-100", name="Oak dining chair")
        made.save()
        return made


def unit_of(org: Organisation, code: str) -> Unit:
    return Unit._base_manager.get(organisation=org, code=code, deleted_at__isnull=True)


def convert(
    org: Organisation, source: str, target: str, factor: Any, item: Item | None = None
) -> UnitConversion:
    with org_context(org):
        made = UnitConversion(
            organisation=org,
            item=item,
            from_unit=unit_of(org, source),
            to_unit=unit_of(org, target),
            factor=factor,
        )
        made.save()
        return made


def codes_of(error: ItemsError, field: str) -> list[str]:
    return [str(e.code) for e in error.error_dict[field]]


# ---- acceptance: the factor is above zero -------------------------------------------------------


def test_an_item_conversion_is_stored_exactly(org: Organisation, chair: Item) -> None:
    made = convert(org, "box", "ea", "12", item=chair)
    made.refresh_from_db()
    assert (made.item_id, made.factor) == (chair.pk, Decimal("12.000000"))
    assert str(made) == "1 box = 12 ea"
    assert made.audit_label() == "1 box = 12 ea (CH-100)"


@pytest.mark.parametrize("factor", ["0", "-12", "0.0000001", None])
def test_a_zero_or_negative_factor_is_rejected(org: Organisation, chair: Item, factor: Any) -> None:
    with pytest.raises(ItemsError) as caught:
        convert(org, "box", "ea", factor, item=chair)
    expected = "inventory.conversion.factor"
    if factor == "0.0000001":  # above zero, but finer than six decimals
        expected = "inventory.conversion.factor_precision"
    assert codes_of(caught.value, "factor") == [expected]


def test_the_message_says_how_to_fix_the_factor(org: Organisation, chair: Item) -> None:
    with pytest.raises(ItemsError) as caught:
        convert(org, "box", "ea", "-1", item=chair)
    assert "Enter a factor above zero, e.g. 12." in str(caught.value)


@pytest.mark.parametrize("factor", ["0", "-1"])
def test_the_database_rejects_a_zero_or_negative_factor(
    org: Organisation, chair: Item, factor: str
) -> None:
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        UnitConversion._base_manager.bulk_create(
            [
                UnitConversion(
                    organisation=org,
                    item=chair,
                    from_unit=unit_of(org, "box"),
                    to_unit=unit_of(org, "ea"),
                    factor=Decimal(factor),
                )
            ]
        )


def test_six_decimals_are_kept(org: Organisation, chair: Item) -> None:
    made = convert(org, "ea", "box", "0.083333", item=chair)
    made.refresh_from_db()
    assert made.factor == Decimal("0.083333")


def test_a_factor_too_large_for_the_column_is_refused(org: Organisation, chair: Item) -> None:
    with pytest.raises(ItemsError) as caught:
        convert(org, "box", "ea", "1000000000000", item=chair)
    assert codes_of(caught.value, "factor") == ["inventory.conversion.factor_precision"]


# ---- units, scope and uniqueness ----------------------------------------------------------------


def test_the_two_units_must_differ(org: Organisation, chair: Item) -> None:
    with pytest.raises(ItemsError) as caught:
        convert(org, "box", "box", "1", item=chair)
    assert codes_of(caught.value, "to_unit") == ["inventory.conversion.same_unit"]
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        box = unit_of(org, "box")
        UnitConversion._base_manager.bulk_create(
            [UnitConversion(organisation=org, from_unit=box, to_unit=box, factor=Decimal(1))]
        )


def test_a_global_conversion_stays_inside_one_dimension(org: Organisation) -> None:
    with pytest.raises(ItemsError) as caught:
        convert(org, "box", "kg", "25")
    assert codes_of(caught.value, "to_unit") == ["inventory.conversion.dimension"]
    assert "Add it under the item instead" in str(caught.value)


def test_an_item_conversion_may_cross_dimensions(org: Organisation, chair: Item) -> None:
    made = convert(org, "box", "kg", "25", item=chair)
    assert made.from_unit.dimension == UnitDimension.COUNT
    assert made.to_unit.dimension == UnitDimension.MASS


def test_a_pair_is_defined_once_per_item(org: Organisation, chair: Item) -> None:
    convert(org, "box", "ea", "12", item=chair)
    with pytest.raises(ItemsError) as caught:
        convert(org, "box", "ea", "10", item=chair)
    assert codes_of(caught.value, "to_unit") == ["inventory.conversion.exists"]
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        UnitConversion._base_manager.bulk_create(
            [
                UnitConversion(
                    organisation=org,
                    item=chair,
                    from_unit=unit_of(org, "box"),
                    to_unit=unit_of(org, "ea"),
                    factor=Decimal(10),
                )
            ]
        )


def test_a_pair_is_defined_once_globally_too(org: Organisation) -> None:
    with pytest.raises(ItemsError) as caught:
        convert(org, "kg", "g", "1000")  # seeded already
    assert codes_of(caught.value, "to_unit") == ["inventory.conversion.exists"]
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        UnitConversion._base_manager.bulk_create(
            [
                UnitConversion(
                    organisation=org,
                    from_unit=unit_of(org, "kg"),
                    to_unit=unit_of(org, "g"),
                    factor=Decimal(1000),
                )
            ]
        )


def test_an_item_may_override_a_global_pair(org: Organisation, chair: Item) -> None:
    made = convert(org, "dz", "ea", "10", item=chair)  # a "dozen" of 10 for this item
    assert made.pk


def test_a_removed_conversion_can_be_defined_again(org: Organisation, chair: Item) -> None:
    first = convert(org, "box", "ea", "12", item=chair)
    first.delete()  # soft delete
    assert convert(org, "box", "ea", "10", item=chair).pk != first.pk


def test_units_and_item_must_belong_to_the_organisation(org: Organisation, chair: Item) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    with org_context(other), pytest.raises(ItemsError) as caught:
        UnitConversion(
            organisation=other,
            item=chair,
            from_unit=unit_of(org, "box"),
            to_unit=unit_of(other, "ea"),
            factor=Decimal(12),
        ).save()
    assert codes_of(caught.value, "item") == ["inventory.conversion.item"]
    assert codes_of(caught.value, "from_unit") == ["inventory.conversion.unit"]


def test_a_unit_with_conversions_cannot_be_hard_deleted(org: Organisation) -> None:
    with org_context(org), pytest.raises(ProtectedError), transaction.atomic():
        Unit._base_manager.filter(organisation=org, code="kg").delete()


def test_changes_are_audited(org: Organisation, chair: Item) -> None:
    made = convert(org, "box", "ea", "12", item=chair)
    with org_context(org):
        made.factor = Decimal("10")
        made.save()
        assert AuditEvent.objects.filter(object_type="items.UnitConversion").count() == 2


# ---- the seed -------------------------------------------------------------------------------


def test_a_new_organisation_gets_the_global_conversions(org: Organisation) -> None:
    with org_context(org):
        rows = {
            (c.from_unit.code, c.to_unit.code, c.factor)
            for c in UnitConversion.objects.select_related("from_unit", "to_unit")
        }
        assert not AuditEvent.objects.filter(object_type="items.UnitConversion").exists()
    assert rows == {(a, b, Decimal(f)) for a, b, f in DEFAULT_CONVERSIONS}
    assert all(c.item_id is None for c in UnitConversion._base_manager.filter(organisation=org))


def test_seeding_conversions_is_idempotent(org: Organisation) -> None:
    assert seed_unit_conversions(org) == 0
    UnitConversion._base_manager.filter(organisation=org, from_unit__code="h").delete()
    assert seed_unit_conversions(org) == 1


def test_seeding_skips_a_pair_defined_the_other_way(org: Organisation) -> None:
    UnitConversion._base_manager.filter(organisation=org, from_unit__code="kg").delete()
    convert(org, "g", "kg", "0.001")
    assert seed_unit_conversions(org) == 0


def test_the_migration_seeds_organisations_created_before_it(org: Organisation) -> None:
    migration = import_module("numo9.items.migrations.0008_unitconversion")
    UnitConversion._base_manager.all().delete()
    migration.seed_existing_organisations(apps, None)
    assert UnitConversion._base_manager.filter(organisation=org).count() == len(DEFAULT_CONVERSIONS)


# ---- isolation ------------------------------------------------------------------------------


def test_the_table_has_forced_row_level_security(org: Organisation) -> None:
    assert rls_flags("items_unitconversion") == (True, True)


def test_raw_sql_sees_only_the_active_organisations_conversions(
    org: Organisation, chair: Item
) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    convert(org, "box", "ea", "12", item=chair)
    with org_context(org), ordinary_role():
        assert raw_count("items_unitconversion") == len(DEFAULT_CONVERSIONS) + 1
    with org_context(other), ordinary_role():
        assert raw_count("items_unitconversion") == len(DEFAULT_CONVERSIONS)
