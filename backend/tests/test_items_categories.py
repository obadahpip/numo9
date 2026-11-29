"""H-01-T02 — ``ItemCategory``: the organisation's tree of item categories (parent, materialised
path, name, sort), at most five levels deep.

Acceptance: the migration applies (with row-level security); the category tree query returns the
categories in display order with their full path; tree operations (create, move with the subtree,
subtree read) keep paths and depths right; a sixth level is refused by the model and by the
database; categories are scoped to their organisation.
"""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction

from numo9.items.categories import full_name, ordered_tree
from numo9.items.models import CATEGORY_MAX_DEPTH, ItemCategory, ItemsError
from numo9.tenancy.context import TenantContextMissing, org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import make_row
from tests.item_helpers import category, ordinary_role, raw_count, rls_flags

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def chain(org: Organisation, levels: int) -> list[ItemCategory]:
    made: list[ItemCategory] = []
    for level in range(1, levels + 1):
        made.append(category(org, f"Level {level}", made[-1] if made else None))
    return made


def test_table_has_row_level_security() -> None:
    assert rls_flags("items_itemcategory") == (True, True)


def test_tree_query_returns_ordered_paths(org: Organisation) -> None:
    hardware = category(org, "Hardware", sort=1)
    lumber = category(org, "Lumber", sort=2)
    category(org, "Services", sort=3)
    fasteners = category(org, "Fasteners", hardware)
    category(org, "hinges", hardware)  # case ignored in name order
    category(org, "Screws", fasteners, sort=2)
    category(org, "Bolts", fasteners, sort=1)
    category(org, "Hardwood", lumber)
    tree = ordered_tree(org)
    assert [(n.full_name, n.depth) for n in tree] == [
        ("Hardware", 1),
        ("Hardware › Fasteners", 2),
        ("Hardware › Fasteners › Bolts", 3),
        ("Hardware › Fasteners › Screws", 3),
        ("Hardware › hinges", 2),
        ("Lumber", 1),
        ("Lumber › Hardwood", 2),
        ("Services", 1),
    ]
    screws = ItemCategory._base_manager.get(name="Screws")
    assert screws.path == hardware.segment + fasteners.segment + screws.segment
    assert screws.ancestor_public_ids() == [hardware.public_id.hex, fasteners.public_id.hex]
    assert full_name(screws) == "Hardware › Fasteners › Screws"
    assert sorted(c.name for c in fasteners.subtree()) == ["Bolts", "Fasteners", "Screws"]


def test_names_are_tidied_and_unique_among_siblings(org: Organisation) -> None:
    hardware = category(org, "  Hardware   tools ")
    assert hardware.name == "Hardware tools"
    category(org, "Screws", hardware)
    category(org, "Screws")  # same name elsewhere in the tree: fine
    for parent in (hardware, None):
        with pytest.raises(IntegrityError), transaction.atomic():
            category(org, "SCREWS", parent)
    with pytest.raises(ItemsError) as error:
        category(org, "   ")
    assert error.value.error_dict["name"][0].code == "inventory.category.name_required"


def test_depth_limit_five_levels(org: Organisation) -> None:
    levels = chain(org, CATEGORY_MAX_DEPTH)
    assert [c.depth for c in levels] == [1, 2, 3, 4, 5]
    with pytest.raises(ItemsError) as error:
        category(org, "Level 6", levels[-1])
    assert error.value.error_dict["parent"][0].code == "inventory.category.too_deep"
    assert "5 levels deep at most" in error.value.error_dict["parent"][0].message
    # The database refuses a sixth level too (a row written without the model's save rules).
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        ItemCategory._base_manager.bulk_create(
            [ItemCategory(organisation=org, name="Level 6", parent=levels[-1], path="x/", depth=6)]
        )


def test_move_carries_the_subtree(org: Organisation) -> None:
    hardware = category(org, "Hardware")
    fasteners = category(org, "Fasteners", hardware)
    screws = category(org, "Screws", fasteners)
    lumber = category(org, "Lumber")
    with org_context(org):
        fasteners.parent = lumber
        fasteners.save()
    screws.refresh_from_db()
    assert screws.path == lumber.segment + fasteners.segment + screws.segment
    assert (fasteners.depth, screws.depth) == (2, 3)
    with org_context(org):
        fasteners.parent = None  # to the top level
        fasteners.save(update_fields=["parent", "updated_at"])
    screws.refresh_from_db()
    fasteners.refresh_from_db()
    assert (fasteners.path, fasteners.depth) == (fasteners.segment, 1)
    assert (screws.path, screws.depth) == (fasteners.segment + screws.segment, 2)
    assert [n.full_name for n in ordered_tree(org)] == [
        "Fasteners",
        "Fasteners › Screws",
        "Hardware",
        "Lumber",
    ]


def test_move_inside_itself_or_too_deep_is_refused(org: Organisation) -> None:
    hardware = category(org, "Hardware")
    fasteners = category(org, "Fasteners", hardware)
    screws = category(org, "Screws", fasteners)
    for parent in (hardware, screws):
        with org_context(org), pytest.raises(ItemsError) as error:
            hardware.parent = parent
            hardware.save()
        assert error.value.error_dict["parent"][0].code == "inventory.category.into_itself"
    hardware.refresh_from_db()
    # A three-level subtree can't go under level 3 (it would reach level 6).
    deep = chain(org, 3)
    with org_context(org), pytest.raises(ItemsError) as error:
        hardware.parent = deep[-1]
        hardware.save()
    assert error.value.error_dict["parent"][0].code == "inventory.category.too_deep"
    with org_context(org):
        hardware.parent = deep[1]  # level 3 + 3 levels = 5: allowed
        hardware.save()
    screws.refresh_from_db()
    assert screws.depth == 5


def test_categories_are_scoped_to_their_organisation(org: Organisation) -> None:
    other = Organisation.objects.create(name="Birch Garage Inc.")
    mine = category(org, "Hardware")
    theirs = category(other, "Hardware")  # same name in another organisation: fine
    with pytest.raises(TenantContextMissing):
        list(ItemCategory.objects.all())
    with org_context(org):
        assert list(ItemCategory.objects.values_list("pk", flat=True)) == [mine.pk]
        with pytest.raises(ItemsError) as error:
            ItemCategory(organisation=org, name="Tools", parent=theirs).save()
        assert error.value.error_dict["parent"][0].code == ("inventory.category.other_organisation")
    assert [n.category.pk for n in ordered_tree(other)] == [theirs.pk]
    # Row-level security: raw SQL as an ordinary role sees only the active organisation's rows.
    with ordinary_role():
        assert raw_count("items_itemcategory") == 0
        with org_context(org):
            assert raw_count("items_itemcategory") == 1


def test_sweep_can_make_a_row(org: Organisation) -> None:
    with org_context(org):
        row = make_row(ItemCategory, org)
    assert isinstance(row, ItemCategory)
    assert row.organisation_id == org.pk and row.depth == 1
