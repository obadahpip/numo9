"""H-03-T04 — back-ordering: ``Item.allow_backorder`` and the organisation default
``OrganisationSettings.inventory_allow_backorder``.

Acceptance: the migrations apply (existing items have no setting of their own, organisations
default to "no back-orders"); an item's own setting wins, an item without one follows the
organisation's default; both changes are in the audit history.
"""

from __future__ import annotations

import pytest
from django.db import connection

from numo9.audit.models import AuditEvent
from numo9.items.models import Item
from numo9.orgsettings.service import get_settings
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import tracked_item

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def column(table: str, name: str) -> tuple[str, str, str | None]:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT data_type, is_nullable, column_default FROM information_schema.columns "
            "WHERE table_name = %s AND column_name = %s",
            [table, name],
        )
        row = cursor.fetchone()
    assert row is not None, f"{table}.{name} is missing"
    return row[0], row[1], row[2]


def set_default(org: Organisation, value: bool) -> None:
    with org_context(org):
        row = get_settings(org)
        row.inventory_allow_backorder = value
        row.save()


def test_the_migrations_add_both_columns() -> None:
    assert column("items_item", "allow_backorder")[:2] == ("boolean", "YES")
    data_type, nullable, default = column(
        "orgsettings_organisationsettings", "inventory_allow_backorder"
    )
    assert (data_type, nullable, default) == ("boolean", "NO", "false")


def test_a_new_item_has_no_setting_of_its_own_and_follows_the_organisation(
    org: Organisation,
) -> None:
    chair = tracked_item(org)
    assert chair.allow_backorder is None
    assert get_settings(org).inventory_allow_backorder is False
    assert chair.backorder_allowed is False
    set_default(org, True)
    chair = Item._base_manager.get(pk=chair.pk)
    assert chair.backorder_allowed is True


@pytest.mark.parametrize(("own", "default"), [(True, False), (False, True)])
def test_the_items_own_setting_wins(org: Organisation, own: bool, default: bool) -> None:
    set_default(org, default)
    chair = tracked_item(org, allow_backorder=own)
    assert Item._base_manager.get(pk=chair.pk).backorder_allowed is own


def test_rows_inserted_without_the_field_get_the_database_defaults(org: Organisation) -> None:
    with org_context(org):
        Item._base_manager.bulk_create([Item(organisation=org, code="BULK-1", name="Bulk")])
    assert Item._base_manager.get(code="BULK-1").allow_backorder is None


def test_changes_are_in_the_audit_history(org: Organisation) -> None:
    chair = tracked_item(org)
    with org_context(org):
        chair.allow_backorder = True
        chair.save()
        event = AuditEvent.objects.filter(
            object_type="items.Item", action__endswith="updated"
        ).last()
        assert event is not None and event.changes.get("allow_backorder") == [None, True]
    set_default(org, True)
    with org_context(org):
        event = AuditEvent.objects.filter(object_type="orgsettings.OrganisationSettings").last()
        assert event is not None
        assert event.changes.get("inventory_allow_backorder") == [False, True]
