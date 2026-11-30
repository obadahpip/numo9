"""H-02-T02 — ``Unit``: the organisation's units of measure (code, translatable name, dimension,
system flag), seeded with the 14 en-CA defaults.

Acceptance: the seed loads 14 units for every new organisation (and for organisations created
before the migration); codes are unique in the organisation with case ignored — by the model with
a message naming the unit that has the code, and by the database; a default unit keeps its code;
units are scoped to their organisation (row-level security).
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, transaction
from django.utils import translation

from numo9.audit.models import AuditEvent
from numo9.items.models import (
    DEFAULT_UNITS,
    ItemsError,
    Unit,
    UnitConversion,
    UnitDimension,
    seed_units,
)
from numo9.tenancy.context import TenantContextMissing, org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import ordinary_role, raw_count, rls_flags

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def unit(org: Organisation, code: str, name: str, **fields: Any) -> Unit:
    with org_context(org):
        made = Unit(organisation=org, code=code, name_i18n={"en-ca": name}, **fields)
        made.save()
        return made


def codes_of(error: ItemsError, field: str) -> list[str]:
    return [str(e.code) for e in error.error_dict[field]]


# ---- acceptance: the seed -----------------------------------------------------------------------


def test_a_new_organisation_gets_the_fourteen_default_units(org: Organisation) -> None:
    with org_context(org):
        rows = list(Unit.objects.order_by("position").values_list("code", "dimension", "is_system"))
        names = [u.name for u in Unit.objects.order_by("position")]
    assert len(rows) == 14 == len(DEFAULT_UNITS)
    assert rows == [(code, dimension, True) for code, _, dimension in DEFAULT_UNITS]
    assert names == [name for _, name, _ in DEFAULT_UNITS]
    assert {d for _, d, _ in rows} == set(UnitDimension.values)  # every dimension has units


def test_each_organisation_has_its_own_units(org: Organisation) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    with org_context(other):
        assert Unit.objects.count() == 14
        assert not Unit.objects.filter(organisation=org).exists()  # scoped to the active org
    with pytest.raises(TenantContextMissing):
        Unit.objects.count()


def test_seeding_is_idempotent_and_fills_what_is_missing(org: Organisation) -> None:
    assert seed_units(org) == 0
    UnitConversion._base_manager.filter(organisation=org, from_unit__code="dz").delete()
    Unit._base_manager.filter(organisation=org, code="dz").delete()
    assert seed_units(org) == 1
    assert Unit._base_manager.filter(organisation=org, code="dz", is_system=True).count() == 1


def test_seeding_skips_a_code_the_organisation_already_has_in_another_case(
    org: Organisation,
) -> None:
    Unit._base_manager.filter(organisation=org, code="box").delete()
    unit(org, "BOX", "Carton box")
    assert seed_units(org) == 0
    assert Unit._base_manager.filter(organisation=org, code__iexact="box").count() == 1


def test_the_migration_seeds_organisations_created_before_it(org: Organisation) -> None:
    migration = import_module("numo9.items.migrations.0007_unit")
    UnitConversion._base_manager.all().delete()
    Unit._base_manager.all().delete()
    migration.seed_existing_organisations(apps, None)
    assert Unit._base_manager.filter(organisation=org).count() == 14


def test_seeded_units_are_not_audited_but_changes_are(org: Organisation) -> None:
    with org_context(org):
        assert not AuditEvent.objects.filter(object_type="items.Unit").exists()
        box = Unit.objects.get(code="box")
        box.name_i18n = {"en-ca": "Box of 12"}
        box.save()
        assert AuditEvent.objects.filter(object_type="items.Unit").count() == 1


# ---- rules ----------------------------------------------------------------------------------


def test_a_custom_unit_is_added(org: Organisation) -> None:
    pallet = unit(org, " plt ", "  Pallet   wrap ", dimension=UnitDimension.COUNT)
    pallet.refresh_from_db()
    assert (pallet.code, pallet.name, pallet.is_system) == ("plt", "Pallet wrap", False)


def test_a_code_is_unique_in_the_organisation_with_case_ignored(org: Organisation) -> None:
    with pytest.raises(ItemsError) as caught:
        unit(org, "KG", "Kilo")
    assert codes_of(caught.value, "code") == ["inventory.unit.code_taken"]
    assert "Kilogram" in str(caught.value)


def test_the_database_refuses_a_duplicate_code_too(org: Organisation) -> None:
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Unit._base_manager.bulk_create(
            [Unit(organisation=org, code="EA", name_i18n={"en-ca": "Each again"})]
        )


def test_a_deleted_units_code_can_be_used_again(org: Organisation) -> None:
    pallet = unit(org, "plt", "Pallet")
    pallet.delete()  # soft delete
    again = unit(org, "PLT", "Pallet")
    assert again.pk != pallet.pk


def test_another_organisation_can_use_the_same_custom_code(org: Organisation) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    unit(org, "plt", "Pallet")
    assert unit(other, "plt", "Pallet").pk


@pytest.mark.parametrize("code", ["", "2box", "big box", "x" * 17, "bo/x"])
def test_a_code_must_be_short_without_spaces_and_start_with_a_letter(
    org: Organisation, code: str
) -> None:
    with pytest.raises(ItemsError) as caught:
        unit(org, code, "Odd")
    assert codes_of(caught.value, "code") == ["inventory.unit.code"]


def test_the_database_checks_the_code_format_and_the_dimension(org: Organisation) -> None:
    for fields in ({"code": "big box"}, {"code": "bag", "dimension": "area"}):
        with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
            Unit._base_manager.bulk_create(
                [Unit(organisation=org, name_i18n={"en-ca": "Bag"}, **fields)]
            )


def test_an_english_name_and_a_known_dimension_are_required(org: Organisation) -> None:
    with org_context(org), pytest.raises(ItemsError) as caught:
        Unit(organisation=org, code="bag", name_i18n={"fr-ca": "Sac"}, dimension="area").save()
    assert codes_of(caught.value, "name_i18n") == ["inventory.unit.name_required"]
    assert codes_of(caught.value, "dimension") == ["inventory.unit.dimension"]


def test_a_default_unit_keeps_its_code_but_can_be_renamed(org: Organisation) -> None:
    with org_context(org):
        box = Unit.objects.get(code="box")
        box.code = "bx"
        with pytest.raises(ItemsError) as caught:
            box.save()
        assert codes_of(caught.value, "code") == ["inventory.unit.system_code"]
        box.code = "box"
        box.name_i18n = {"en-ca": "Carton"}
        box.save()
    box.refresh_from_db()
    assert (box.code, box.name) == ("box", "Carton")


def test_a_custom_units_code_can_change(org: Organisation) -> None:
    pallet = unit(org, "plt", "Pallet")
    with org_context(org):
        pallet.code = "pal"
        pallet.save()
    assert Unit._base_manager.get(pk=pallet.pk).code == "pal"


def test_the_name_follows_the_language_and_falls_back_to_english(org: Organisation) -> None:
    pallet = unit(org, "plt", "Pallet")
    pallet.name_i18n = {"en-ca": "Pallet", "fr-ca": "Palette"}
    with translation.override("fr-ca"):
        assert pallet.name == "Palette"
    with translation.override("fr-ca"):
        assert Unit._base_manager.get(organisation=org, code="ea").name == "Each"  # not yet in FR
    assert pallet.audit_label() == "plt — Pallet"


# ---- isolation ------------------------------------------------------------------------------


def test_the_table_has_forced_row_level_security(org: Organisation) -> None:
    assert rls_flags("items_unit") == (True, True)


def test_raw_sql_sees_only_the_active_organisations_units(org: Organisation) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    unit(other, "plt", "Pallet")
    with org_context(org), ordinary_role():
        assert raw_count("items_unit") == 14
    with org_context(other), ordinary_role():
        assert raw_count("items_unit") == 15
