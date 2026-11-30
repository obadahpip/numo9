"""H-01-T04 — database constraints of ``Item``: unique (organisation, lower(SKU)), unique
(organisation, lower(code)), partial unique (organisation, barcode) where a barcode is present,
and a check that the type is one of tracked / untracked / service.

Acceptance: duplicate inserts raise IntegrityError — case variants included — while items
without a SKU or barcode, and another organisation's items, never clash. Rows are also written
with ``bulk_create`` / ``update`` (no model save rules) to prove the database itself refuses them.
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, connection, transaction

from numo9.items.models import Item, ItemsError, ItemStatus, ItemType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def item(org: Organisation, code: str, **fields: Any) -> Item:
    with org_context(org):
        made = Item(organisation=org, code=code, name=f"Item {code}", **fields)
        made.save()
        return made


def raw(org: Organisation, code: str, **fields: Any) -> None:
    """Insert without the model's save rules (no trimming, no validation)."""
    with org_context(org):
        Item._base_manager.bulk_create(
            [Item(organisation=org, code=code, name=f"Item {code}", **fields)]
        )


def refused(write: Any, *args: Any, **kwargs: Any) -> None:
    # The model names the clash first (H-01-T10, ``inventory.item.*_taken``); raw inserts reach
    # the database, whose index refuses them.
    errors = IntegrityError if write is raw else (IntegrityError, ItemsError)
    with pytest.raises(errors), transaction.atomic():
        write(*args, **kwargs)


def test_sku_unique_per_organisation_case_and_spaces_ignored(org: Organisation) -> None:
    item(org, "CH-100", sku="CH-100")
    refused(item, org, "CH-101", sku="ch-100")  # case variant
    refused(item, org, "CH-102", sku="  CH-100 ")  # trimmed by the model, then refused
    refused(raw, org, "CH-103", sku="Ch-100")  # the database alone refuses it
    item(org, "CH-104", sku="CH-1000")
    # Items without a SKU never clash (NULL), and a blank SKU is stored as none.
    assert item(org, "NOSKU-1", sku="").sku is None
    assert item(org, "NOSKU-2").sku is None
    refused(raw, org, "BLANK", sku="")


def test_code_unique_per_organisation_case_ignored_archived_included(org: Organisation) -> None:
    first = item(org, "DESIGN")
    refused(item, org, "design")
    refused(raw, org, "Design")
    with org_context(org):
        first.archive()
    refused(item, org, "DESIGN")  # an archived item keeps its code
    refused(raw, org, "")  # no blank code


def test_barcode_unique_when_present(org: Organisation) -> None:
    item(org, "A", barcode="062000123456")
    refused(item, org, "B", barcode="062000123456")
    refused(item, org, "C", barcode="0 62000 12345 6")  # spaces removed by the model
    refused(raw, org, "D", barcode="062000123456")
    # Leading zeros are significant: a different barcode.
    assert item(org, "E", barcode="62000123456").barcode == "62000123456"
    item(org, "F")
    item(org, "G", barcode="  ")  # blank = no barcode
    with org_context(org):
        assert Item.objects.filter(barcode__isnull=True).count() == 2
    refused(raw, org, "H", barcode="")


def test_type_and_status_must_be_known(org: Organisation) -> None:
    made = item(org, "A")
    with org_context(org):
        for fields in (
            {"type": "kit"},
            {"type": ""},
            {"status": "deleted", "archived_at": None},
        ):
            refused(Item._base_manager.filter(pk=made.pk).update, **fields)
        for kind in ItemType.values:
            Item._base_manager.filter(pk=made.pk).update(
                type=kind, is_tracked=kind == ItemType.TRACKED
            )
    refused(raw, org, "B", type="bundle")
    assert ItemStatus.values == ["active", "archived"]


def test_another_organisation_may_use_the_same_values(org: Organisation) -> None:
    other = Organisation.objects.create(name="Birch Garage Inc.")
    values = {"sku": "CH-100", "barcode": "062000123456"}
    item(org, "CH-100", **values)
    assert item(other, "ch-100", **values).pk


def test_constraints_are_indexes_for_lookups() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'items_item'")
        names = {row[0] for row in cursor.fetchall()}
    assert {"items_item_code_unique", "items_item_sku_unique", "items_item_barcode_unique"} <= names


def test_migration_renames_clashing_archived_codes(org: Organisation) -> None:
    """Before the rule, an archived item's code could be reused: the migration renames the
    archived duplicate (the active item keeps its code) and fills blank codes."""
    migration = import_module(
        "numo9.items.migrations.0004_remove_item_items_item_code_unique_and_more"
    )
    with connection.cursor() as cursor:
        cursor.execute("DROP INDEX items_item_code_unique")  # an expression index
        cursor.execute("ALTER TABLE items_item DROP CONSTRAINT items_item_code_not_blank")
    old = item(org, "DESIGN", status=ItemStatus.ARCHIVED)
    raw(org, "design")
    raw(org, "")
    with org_context(org):
        current = Item._base_manager.get(organisation=org, code="design")
        migration.unique_codes(apps, None)
        old.refresh_from_db()
        current.refresh_from_db()
        blank = Item._base_manager.get(organisation=org, name="Item ")
    assert (old.code, current.code) == (f"DESIGN~{old.pk}", "design")
    assert blank.code == f"ITEM-{blank.pk}"
