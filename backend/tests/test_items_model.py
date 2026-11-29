"""H-01-T03 — ``Item`` fields: code, name, description, type (tracked / untracked / service), SKU,
barcode, category, sales / purchase / inventory / COGS accounts, sales / purchase tax codes, base
sale price and base cost, sold / purchased, status (active / archived), image and custom fields,
on ``OrgOwnedModel``.

Acceptance: the migration applies (existing rows keep working: untracked, active, archived rows
archived); model validation refuses accounts, tax codes and records that don't fit; the derived
fields (``is_tracked``, ``archived_at``, tax keys) follow and the database checks them; items are
scoped to their organisation and the tenant sweep can make one.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from numo9.files.models import Document
from numo9.items.models import Item, ItemsError, ItemStatus, ItemType
from numo9.ledger.models import Account
from numo9.tax.models import TaxCode
from numo9.tax.seed import install_tax_table
from numo9.tenancy.context import TenantContextMissing, org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import make_row
from tests.item_helpers import category, ordinary_role, raw_count, rls_flags
from tests.ledger_helpers import account

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    organisation = Organisation.objects.create(name="Maple & Pine Supply Co.")
    install_tax_table(organisation)
    return organisation


@pytest.fixture
def accounts(org: Organisation) -> dict[str, Account]:
    with org_context(org):
        return {
            "sales": account(org, "4000", "Sales", subtype="revenue"),
            "rent": account(org, "5400", "Rent"),
            "inventory": account(org, "1500", "Inventory", subtype="inventory"),
            "cogs": account(org, "5000", "Cost of goods sold", subtype="cost_of_sales"),
        }


def tax_code(org: Organisation, key: str) -> TaxCode:
    code = TaxCode._base_manager.filter(organisation=org, code=key).order_by("-version").first()
    assert code is not None
    return code


def item(org: Organisation, **fields: Any) -> Item:
    values: dict[str, Any] = {"code": "CH-100", "name": "Oak dining chair"}
    values.update(fields)
    with org_context(org):
        made = Item(organisation=org, **values)
        made.save()
        return made


def codes(error: pytest.ExceptionInfo[ItemsError]) -> dict[str, list[str]]:
    return {f: [e.code or "" for e in errs] for f, errs in error.value.error_dict.items()}


def test_table_has_row_level_security_and_defaults(org: Organisation) -> None:
    assert rls_flags("items_item") == (True, True)
    made = item(org)
    made.refresh_from_db()
    assert (made.type, made.status, made.is_sold, made.is_purchased, made.custom_fields) == (
        ItemType.UNTRACKED,
        ItemStatus.ACTIVE,
        True,
        True,
        {},
    )
    assert (made.sku, made.barcode, made.is_tracked, made.archived_at) == (None, None, False, None)


def test_full_tracked_item(org: Organisation, accounts: dict[str, Account]) -> None:
    hinges = category(org, "Hinges", category(org, "Hardware"))
    with org_context(org):
        image = Document(organisation=org, name="chair.jpg", file_key="org/x/chair.jpg")
        image.save()
    made = item(
        org,
        description="Solid oak, natural finish",
        type=ItemType.TRACKED,
        sku="  CH-100 ",
        barcode=" 0 62000 12345 6 ",
        category=hinges,
        base_sale_price=Decimal("129.00"),
        base_cost=Decimal("80.00"),
        sales_account=accounts["sales"],
        purchase_account=accounts["cogs"],
        inventory_account=accounts["inventory"],
        cogs_account=accounts["cogs"],
        sales_tax_code=tax_code(org, "sales.ON.standard"),
        purchase_tax_code=tax_code(org, "purchase.ON.standard"),
        image=image,
        custom_fields={"finish": "natural"},
    )
    made.refresh_from_db()
    assert made.is_tracked and made.type == ItemType.TRACKED
    assert (made.sku, made.barcode) == ("CH-100", "062000123456")  # leading zero kept
    assert (made.sales_price, made.base_cost) == (Decimal("129.0000"), Decimal("80.0000"))
    assert (made.sales_tax_key, made.purchase_tax_key) == (
        "sales.ON.standard",
        "purchase.ON.standard",
    )
    assert made.default_price("sales") == Decimal("129.0000")
    assert made.category_id == hinges.pk and made.image_id == image.pk
    assert made.custom_fields == {"finish": "natural"}


def test_type_change_keeps_is_tracked_in_step(org: Organisation) -> None:
    made = item(org, type=ItemType.TRACKED)
    with org_context(org):
        made.type = ItemType.SERVICE
        made.save(update_fields=["type", "updated_at"])
    made.refresh_from_db()
    assert (made.type, made.is_tracked, made.is_service) == (ItemType.SERVICE, False, True)
    # The database keeps the mirror honest even without the model's save rules.
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Item._base_manager.filter(pk=made.pk).update(is_tracked=True)


def test_archive_and_reactivate(org: Organisation) -> None:
    made = item(org)
    with org_context(org):
        made.archive()
        assert made.is_archived and made.archived_at is not None
        made.reactivate()
    made.refresh_from_db()
    assert made.status == ItemStatus.ACTIVE
    assert made.archived_at is None
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Item._base_manager.filter(pk=made.pk).update(status=ItemStatus.ARCHIVED)


def test_accounts_must_fit_their_use(org: Organisation, accounts: dict[str, Account]) -> None:
    cases: list[tuple[dict[str, Any], str]] = [
        ({"sales_account": accounts["rent"]}, "sales_account"),
        ({"purchase_account": accounts["sales"]}, "purchase_account"),
        ({"type": ItemType.TRACKED, "inventory_account": accounts["cogs"]}, "inventory_account"),
        ({"cogs_account": accounts["rent"]}, "cogs_account"),
    ]
    for fields, field in cases:
        with pytest.raises(ItemsError) as error:
            item(org, **fields)
        assert codes(error) == {field: [f"inventory.item.{field}"]}
    # Only tracked stock has an inventory account (services never touch stock).
    with pytest.raises(ItemsError) as error:
        item(org, type=ItemType.SERVICE, inventory_account=accounts["inventory"])
    assert codes(error) == {"inventory_account": ["inventory.item.inventory_account_untracked"]}


def test_tax_codes_must_be_of_their_side(org: Organisation) -> None:
    with pytest.raises(ItemsError) as error:
        item(org, sales_tax_code=tax_code(org, "purchase.ON.standard"))
    assert codes(error) == {"sales_tax_code": ["inventory.item.sales_tax_code"]}
    groceries = item(org, code="BREAD", sales_tax_code=tax_code(org, "sales.zero_rated"))
    assert groceries.is_taxable is False


def test_required_fields_and_prices(org: Organisation) -> None:
    with pytest.raises(ItemsError) as error:
        item(org, code="  ", name="", sales_price=Decimal("-1"))
    assert codes(error) == {
        "code": ["inventory.item.code_required"],
        "name": ["inventory.item.name_required"],
        "sales_price": ["inventory.item.negative_price"],
    }
    with pytest.raises(ItemsError) as error:
        item(org, custom_fields=["not", "an", "object"])
    assert codes(error) == {"custom_fields": ["inventory.item.custom_fields"]}


def test_records_of_another_organisation_are_refused(
    org: Organisation, accounts: dict[str, Account]
) -> None:
    other = Organisation.objects.create(name="Birch Garage Inc.")
    install_tax_table(other)
    with org_context(other):
        their_sales = account(other, "4000", "Sales", subtype="revenue")
    their_category = category(other, "Hardware")
    for fields, field in (
        ({"sales_account": their_sales}, "sales_account"),
        ({"category": their_category}, "category"),
        ({"sales_tax_code": tax_code(other, "sales.ON.standard")}, "sales_tax_code"),
    ):
        with pytest.raises(ItemsError) as error:
            item(org, **fields)
        assert list(codes(error)) == [field]


def test_items_are_scoped_to_their_organisation(org: Organisation) -> None:
    other = Organisation.objects.create(name="Birch Garage Inc.")
    mine = item(org)
    item(other)  # the same code in another organisation: fine
    with pytest.raises(TenantContextMissing):
        list(Item.objects.all())
    with org_context(org):
        assert list(Item.objects.values_list("pk", flat=True)) == [mine.pk]
        row = make_row(Item, org)  # the tenant sweep can make an item
        assert isinstance(row, Item) and row.organisation_id == org.pk
    with ordinary_role():
        assert raw_count("items_item") == 0
        with org_context(other):
            assert raw_count("items_item") == 1


def test_data_migration_archives_stub_rows(org: Organisation) -> None:
    """Rows archived by the D-01-T02 stub (only ``archived_at`` set) become status archived."""
    from importlib import import_module

    migration = import_module(
        "numo9.items.migrations.0003_remove_item_items_item_untracked_until_h01_and_more"
    )
    with connection.cursor() as cursor:  # the pre-H-01 state: no status rule yet
        cursor.execute("ALTER TABLE items_item DROP CONSTRAINT items_item_status_archived_at")
    made = item(org)
    with org_context(org):
        Item._base_manager.filter(pk=made.pk).update(archived_at=timezone.now())
        migration.archived_rows_status(apps, None)
        made.refresh_from_db()
    assert made.status == ItemStatus.ARCHIVED
