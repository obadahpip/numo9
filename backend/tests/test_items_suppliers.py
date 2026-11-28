"""H-01-T05 — ``ItemSupplier``: an item's suppliers (supplier contact, supplier SKU, last cost,
currency, lead time, minimum order quantity, preferred flag), one preferred supplier per item.

Acceptance: a second preferred supplier is rejected — by the model with a message naming the
current one, and by the database; the supplier must be a supplier of the organisation; links are
scoped to their organisation (row-level security, tenant sweep).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.contacts.models import Contact
from numo9.items.models import Item, ItemsError, ItemSupplier
from numo9.tenancy.context import TenantContextMissing, org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import make_row
from tests.contact_helpers import contact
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


def supplier(org: Organisation, name: str, **fields: Any) -> Contact:
    with org_context(org):
        return contact(org, name, roles=["supplier"], **fields)


def link(org: Organisation, item: Item, who: Contact, **fields: Any) -> ItemSupplier:
    with org_context(org):
        made = ItemSupplier(organisation=org, item=item, supplier=who, **fields)
        made.save()
        return made


def codes(error: pytest.ExceptionInfo[ItemsError]) -> dict[str, list[str]]:
    return {f: [e.code or "" for e in errs] for f, errs in error.value.error_dict.items()}


def test_table_has_row_level_security() -> None:
    assert rls_flags("items_itemsupplier") == (True, True)


def test_supplier_link_fields(org: Organisation, chair: Item) -> None:
    vermont = supplier(org, "Vermont Chair Co.", currency="USD")
    made = link(
        org,
        chair,
        vermont,
        supplier_sku=" VCC-3301 ",
        last_cost=Decimal("61.00"),
        lead_time_days=21,
        min_order_qty=Decimal("24"),
    )
    made.refresh_from_db()
    assert (made.supplier_sku, made.currency, made.last_cost, made.lead_time_days) == (
        "VCC-3301",
        "USD",  # the supplier's currency by default
        Decimal("61.0000"),
        21,
    )
    assert made.min_order_qty == Decimal("24.0000") and made.preferred is False
    assert link(org, chair, supplier(org, "Laurentian Woodworks"), currency="cad").currency == (
        "CAD"
    )
    with org_context(org):
        assert chair.supplier_links.count() == 2


def test_one_preferred_supplier_per_item(org: Organisation, chair: Item) -> None:
    laurentian = supplier(org, "Laurentian Woodworks")
    vermont = supplier(org, "Vermont Chair Co.")
    first = link(org, chair, laurentian, preferred=True)
    with pytest.raises(ItemsError) as error:
        link(org, chair, vermont, preferred=True)
    assert codes(error) == {"preferred": ["inventory.supplier.preferred_taken"]}
    assert "already has a preferred supplier (Laurentian Woodworks)" in str(error.value)
    # The database refuses it too (a row written without the model's rules).
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        ItemSupplier._base_manager.bulk_create(
            [
                ItemSupplier(
                    organisation=org, item=chair, supplier=vermont, currency="CAD", preferred=True
                )
            ]
        )
    second = link(org, chair, vermont)
    with org_context(org):
        second.make_preferred()
    first.refresh_from_db()
    second.refresh_from_db()
    assert (first.preferred, second.preferred) == (False, True)
    # Another item can have its own preferred supplier.
    with org_context(org):
        table = Item(organisation=org, code="TB-200", name="Oak table")
        table.save()
    assert link(org, table, laurentian, preferred=True).preferred


def test_a_supplier_once_per_item(org: Organisation, chair: Item) -> None:
    laurentian = supplier(org, "Laurentian Woodworks")
    link(org, chair, laurentian)
    with pytest.raises(IntegrityError), transaction.atomic():
        link(org, chair, laurentian)


def test_values_are_checked(org: Organisation, chair: Item) -> None:
    laurentian = supplier(org, "Laurentian Woodworks")
    with pytest.raises(ItemsError) as error:
        link(org, chair, laurentian, currency="XX")
    assert codes(error) == {"currency": ["inventory.supplier.currency"]}
    with org_context(org):
        customer = contact(org, "Maple Café")  # a customer, not a supplier
    with pytest.raises(ItemsError) as error:
        link(org, chair, customer)
    assert codes(error) == {"supplier": ["inventory.supplier.not_supplier"]}
    for fields in ({"last_cost": Decimal("-1")}, {"min_order_qty": Decimal("0")}):
        with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
            ItemSupplier._base_manager.bulk_create(
                [
                    ItemSupplier(
                        organisation=org, item=chair, supplier=laurentian, currency="CAD", **fields
                    )
                ]
            )


def test_a_linked_supplier_cant_be_deleted(org: Organisation, chair: Item) -> None:
    from django.db.models import ProtectedError

    laurentian = supplier(org, "Laurentian Woodworks")
    link(org, chair, laurentian)
    with org_context(org), pytest.raises(ProtectedError):
        Contact._base_manager.filter(pk=laurentian.pk).delete()


def test_links_are_scoped_to_their_organisation(org: Organisation, chair: Item) -> None:
    other = Organisation.objects.create(name="Birch Garage Inc.")
    theirs = supplier(other, "Birch Lumber")
    with pytest.raises(ItemsError) as error:
        link(org, chair, theirs)
    assert codes(error) == {"supplier": ["inventory.supplier.not_supplier"]}
    mine = link(org, chair, supplier(org, "Laurentian Woodworks"))
    with pytest.raises(TenantContextMissing):
        list(ItemSupplier.objects.all())
    with org_context(other):
        assert not ItemSupplier.objects.exists()
        row = make_row(ItemSupplier, other)  # the tenant sweep can make a link
        assert isinstance(row, ItemSupplier) and row.organisation_id == other.pk
    with org_context(org):
        assert list(ItemSupplier.objects.values_list("pk", flat=True)) == [mine.pk]
    with ordinary_role():
        assert raw_count("items_itemsupplier") == 0
        with org_context(org):
            assert raw_count("items_itemsupplier") == 1
