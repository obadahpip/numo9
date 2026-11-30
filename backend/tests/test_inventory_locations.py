"""H-03-T02 — ``Location``: the organisation's stock locations (warehouse → zone → bin) with one
default, and the "Main" default seeded when Inventory is activated.

Acceptance: one default is enforced — by the model (with a message naming the current default)
and by a partial unique index; the first entitlement to Inventory creates "Main" as the default
(and the migration seeds organisations already entitled); codes are unique with case ignored;
the tree is at most three levels and can't loop; locations are scoped to their organisation
(row-level security).
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, transaction

from numo9.entitlements import activation
from numo9.entitlements.engine import resolve_entitlements
from numo9.entitlements.models import OrgProductHistory, SubscriptionStatus
from numo9.inventory.locations import (
    DEFAULT_LOCATION_CODE,
    default_location,
    make_default,
    seed_default_location,
)
from numo9.inventory.models import InventoryError, Location, LocationStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.entitlement_helpers import package, subscribe
from tests.item_helpers import ordinary_role, raw_count, rls_flags

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def location(org: Organisation, code: str, name: str, **fields: Any) -> Location:
    with org_context(org):
        made = Location(organisation=org, code=code, name=name, **fields)
        made.save()
        return made


def codes_of(error: InventoryError, field: str) -> list[str]:
    return [str(e.code) for e in error.error_dict[field]]


def live(org: Organisation) -> list[Location]:
    return list(Location._base_manager.filter(organisation=org, deleted_at__isnull=True))


# ---- acceptance: one default ------------------------------------------------------------------


def test_the_model_refuses_a_second_default_naming_the_current_one(org: Organisation) -> None:
    seed_default_location(org)
    with pytest.raises(InventoryError) as caught:
        location(org, "MTL", "Montréal Store", is_default=True)
    assert codes_of(caught.value, "is_default") == ["inventory.location.default_taken"]
    assert "Main is already the default location" in str(caught.value)


def test_the_database_refuses_a_second_default_too(org: Organisation) -> None:
    seed_default_location(org)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Location._base_manager.bulk_create(
            [Location(organisation=org, code="MTL", name="Montréal Store", is_default=True)]
        )


def test_a_soft_deleted_default_does_not_count(org: Organisation) -> None:
    seed_default_location(org)
    main = Location._base_manager.get(organisation=org)
    with org_context(org):
        main.is_default = False
        main.save()
        main.soft_delete()
    store = location(org, "MTL", "Montréal Store", is_default=True)
    assert store.is_default


def test_each_organisation_has_its_own_default(org: Organisation) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    seed_default_location(org)
    seed_default_location(other)
    assert Location._base_manager.filter(is_default=True).count() >= 2
    assert default_location(org).organisation_id == org.pk
    assert default_location(other).organisation_id == other.pk


def test_make_default_moves_the_default_in_one_step(org: Organisation) -> None:
    seed_default_location(org)
    store = location(org, "MTL", "Montréal Store")
    make_default(store)
    defaults = Location._base_manager.filter(organisation=org, is_default=True)
    assert list(defaults.values_list("code", flat=True)) == ["MTL"]


def test_an_archived_location_cannot_be_the_default(org: Organisation) -> None:
    seed_default_location(org)
    van = location(org, "VAN2", "Van 2", status=LocationStatus.ARCHIVED)
    with pytest.raises(InventoryError) as caught:
        make_default(van)
    assert codes_of(caught.value, "is_default") == ["inventory.location.default_archived"]
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Location._base_manager.filter(pk=van.pk).update(is_default=True)  # database check


# ---- acceptance: "Main" seeded on activation ---------------------------------------------------


def test_the_first_entitlement_to_inventory_creates_main_as_the_default(
    org: Organisation,
) -> None:
    assert live(org) == []
    subscribe(org, package("growth", ["accounting", "inventory"]), SubscriptionStatus.ACTIVE)
    assert "inventory" in resolve_entitlements(org).products
    [main] = live(org)
    assert (main.code, main.name, main.is_default, main.status, main.depth) == (
        DEFAULT_LOCATION_CODE,
        "Main",
        True,
        LocationStatus.ACTIVE,
        1,
    )
    resolve_entitlements(org)  # a second resolution changes nothing
    assert len(live(org)) == 1


def test_a_package_without_inventory_creates_no_location(org: Organisation) -> None:
    subscribe(org, package("starter", ["accounting"]), SubscriptionStatus.ACTIVE)
    assert "inventory" not in resolve_entitlements(org).products
    assert live(org) == []


def test_activation_does_not_add_main_when_the_organisation_has_locations(
    org: Organisation,
) -> None:
    location(org, "WH1", "Warehouse 1", is_default=True)
    subscribe(org, package("growth", ["inventory"]), SubscriptionStatus.ACTIVE)
    resolve_entitlements(org)
    assert [loc.code for loc in live(org)] == ["WH1"]


def test_a_failing_activation_handler_never_breaks_the_entitlement_answer(
    org: Organisation, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(organisation: Any) -> None:
        raise RuntimeError("boom")

    monkeypatch.setitem(activation._HANDLERS, "inventory", [broken])
    subscribe(org, package("growth", ["inventory"]), SubscriptionStatus.ACTIVE)
    assert "inventory" in resolve_entitlements(org).products
    assert OrgProductHistory._base_manager.filter(
        organisation=org, product__code="inventory"
    ).exists()


def test_the_migration_seeds_organisations_already_entitled(org: Organisation) -> None:
    migration = import_module("numo9.inventory.migrations.0001_location")
    without = Organisation.objects.create(name="Northern Lights Ltd.")
    subscribe(org, package("growth", ["inventory"]), SubscriptionStatus.ACTIVE)
    resolve_entitlements(org)
    Location._base_manager.all().delete()
    migration.seed_entitled_organisations(apps, None)
    assert [loc.code for loc in live(org)] == ["MAIN"]
    assert live(without) == []


def test_default_location_seeds_main_lazily_and_seeding_is_idempotent(
    org: Organisation,
) -> None:
    assert default_location(org).code == "MAIN"
    assert seed_default_location(org) is False
    assert len(live(org)) == 1


def test_the_seed_is_not_audited_but_changes_are(org: Organisation) -> None:
    from numo9.audit.models import AuditEvent

    seed_default_location(org)
    with org_context(org):
        assert not AuditEvent.objects.filter(object_type="inventory.Location").exists()
        main = Location.objects.get(code="MAIN")
        main.name = "Main Warehouse"
        main.save()
        assert AuditEvent.objects.filter(object_type="inventory.Location").count() == 1


# ---- rules ------------------------------------------------------------------------------------


def test_a_location_is_added_and_tidied(org: Organisation) -> None:
    store = location(
        org,
        " MTL ",
        "  Montréal   Store ",
        address_line1="455 rue Sainte-Catherine O",
        city="Montréal",
        province="qc",
        postal_code="h3b 1a6",
    )
    store.refresh_from_db()
    assert (store.code, store.name, store.province, store.postal_code) == (
        "MTL",
        "Montréal Store",
        "QC",
        "H3B 1A6",
    )
    assert (store.is_default, store.status, store.archived_at) == (
        False,
        LocationStatus.ACTIVE,
        None,
    )


def test_a_code_is_unique_with_case_ignored(org: Organisation) -> None:
    location(org, "MTL", "Montréal Store")
    with pytest.raises(InventoryError) as caught:
        location(org, "mtl", "Another store")
    assert codes_of(caught.value, "code") == ["inventory.location.code_taken"]
    assert "Montréal Store" in str(caught.value)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Location._base_manager.bulk_create([Location(organisation=org, code="Mtl", name="X")])


def test_the_same_code_is_fine_in_another_organisation(org: Organisation) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    location(org, "MTL", "Montréal Store")
    assert location(other, "MTL", "Montréal Store").pk is not None


@pytest.mark.parametrize("code", ["", "with space", "-dash-first", "x" * 33])
def test_a_code_must_be_short_and_without_spaces(org: Organisation, code: str) -> None:
    with pytest.raises(InventoryError) as caught:
        location(org, code, "Store")
    assert codes_of(caught.value, "code") == ["inventory.location.code"]


def test_a_name_is_required(org: Organisation) -> None:
    with pytest.raises(InventoryError) as caught:
        location(org, "MTL", "   ")
    assert codes_of(caught.value, "name") == ["inventory.location.name_required"]


def test_the_tree_is_three_levels_deep_at_most(org: Organisation) -> None:
    main = location(org, "MAIN", "Main Warehouse")
    zone = location(org, "MAIN-A", "Zone A", parent=main)
    bin_ = location(org, "MAIN-A-01", "Bin A-01", parent=zone)
    assert (main.depth, zone.depth, bin_.depth) == (1, 2, 3)
    assert bin_.path_label() == "Main Warehouse › Zone A › Bin A-01"
    with pytest.raises(InventoryError) as caught:
        location(org, "MAIN-A-01-X", "Shelf", parent=bin_)
    assert codes_of(caught.value, "parent") == ["inventory.location.too_deep"]


def test_moving_a_location_carries_its_subtree_and_keeps_the_depth_limit(
    org: Organisation,
) -> None:
    main = location(org, "MAIN", "Main Warehouse")
    store = location(org, "MTL", "Montréal Store")
    zone = location(org, "MAIN-A", "Zone A", parent=main)
    bin_ = location(org, "MAIN-A-01", "Bin A-01", parent=zone)
    with org_context(org):
        zone.parent = store
        zone.save()
    bin_.refresh_from_db()
    assert (bin_.depth, bin_.path_label()) == (3, "Montréal Store › Zone A › Bin A-01")
    back = location(org, "BR", "Back room", parent=store)
    with org_context(org), pytest.raises(InventoryError) as caught:
        zone.parent = back  # zone has a bin: 2 + 2 levels
        zone.save()
    assert codes_of(caught.value, "parent") == ["inventory.location.too_deep"]


def test_a_location_cannot_go_inside_itself(org: Organisation) -> None:
    main = location(org, "MAIN", "Main Warehouse")
    zone = location(org, "MAIN-A", "Zone A", parent=main)
    with org_context(org), pytest.raises(InventoryError) as caught:
        main.parent = zone
        main.save()
    assert codes_of(caught.value, "parent") == ["inventory.location.into_itself"]


def test_a_parent_from_another_organisation_or_archived_is_refused(org: Organisation) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    elsewhere = location(other, "NL", "Northern warehouse")
    with pytest.raises(InventoryError) as caught:
        location(org, "Z", "Zone", parent=elsewhere)
    assert codes_of(caught.value, "parent") == ["inventory.location.parent"]
    van = location(org, "VAN2", "Van 2", status=LocationStatus.ARCHIVED)
    with pytest.raises(InventoryError) as caught:
        location(org, "VAN2-S", "Shelf", parent=van)
    assert codes_of(caught.value, "parent") == ["inventory.location.parent_archived"]


def test_status_and_archived_at_move_together(org: Organisation) -> None:
    van = location(org, "VAN2", "Van 2", status=LocationStatus.ARCHIVED)
    assert van.archived_at is not None
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Location._base_manager.filter(pk=van.pk).update(archived_at=None)


# ---- isolation --------------------------------------------------------------------------------


def test_the_table_has_forced_row_level_security(org: Organisation) -> None:
    assert rls_flags("inventory_location") == (True, True)


def test_raw_sql_sees_only_the_active_organisations_locations(org: Organisation) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    seed_default_location(org)
    seed_default_location(other)
    location(other, "MTL", "Montréal Store")
    with org_context(org), ordinary_role():
        assert raw_count("inventory_location") == 1
    with org_context(other), ordinary_role():
        assert raw_count("inventory_location") == 2
