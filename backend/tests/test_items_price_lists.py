"""H-01-T06 — price lists: ``PriceList`` (name, currency, tax-inclusive, default),
``PriceListItem`` (list, item, price, minimum quantity, valid from / to), ``ContactPriceList``
(the list a customer buys from) and ``CustomerItemPrice`` (a customer's own price).

Acceptance: overlapping validity for the same item / list / minimum quantity is rejected — by the
model with a message naming the existing price and by the database (exclusion constraint) —
while quantity breaks and back-to-back periods are allowed; the same rule holds for customer
prices. One default list per organisation, one list per customer; everything is scoped to its
organisation (row-level security, tenant sweep).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.contacts.models import Contact
from numo9.items.models import (
    ContactPriceList,
    CustomerItemPrice,
    Item,
    ItemsError,
    PriceList,
    PriceListItem,
)
from numo9.tenancy.context import TenantContextMissing, org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import make_row
from tests.contact_helpers import contact
from tests.item_helpers import ordinary_role, raw_count, rls_flags

pytestmark = pytest.mark.django_db
JAN, JUN, DEC = dt.date(2027, 1, 1), dt.date(2027, 6, 30), dt.date(2027, 12, 31)
TABLES = ("pricelist", "pricelistitem", "contactpricelist", "customeritemprice")


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def chair(org: Organisation) -> Item:
    with org_context(org):
        made = Item(organisation=org, code="CH-100", name="Oak dining chair")
        made.save()
        return made


def save(org: Organisation, model: type[Any], **fields: Any) -> Any:
    with org_context(org):
        made = model(organisation=org, **fields)
        made.save()
        return made


def customer(org: Organisation, name: str = "Maple Café", **fields: Any) -> Contact:
    with org_context(org):
        return contact(org, name, **fields)


def codes(error: pytest.ExceptionInfo[ItemsError]) -> dict[str, list[str]]:
    return {f: [e.code or "" for e in errs] for f, errs in error.value.error_dict.items()}


def raw(org: Organisation, model: type[Any], **fields: Any) -> None:
    """Insert without the model's rules: the database alone must refuse it."""
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        model._base_manager.bulk_create([model(organisation=org, **fields)])


@pytest.mark.parametrize("table", TABLES)
def test_tables_have_row_level_security(table: str) -> None:
    assert rls_flags(f"items_{table}") == (True, True)


def test_price_list_fields_and_one_default(org: Organisation) -> None:
    base = save(org, PriceList, name=" Base ", is_default=True)
    us = save(org, PriceList, name="US retail", currency="usd", tax_inclusive=True)
    assert (base.name, base.currency, us.currency, us.tax_inclusive) == ("Base", "CAD", "USD", True)
    with pytest.raises(ItemsError) as error:
        save(org, PriceList, name="Wholesale", is_default=True)
    assert codes(error) == {"is_default": ["inventory.pricelist.default_taken"]}
    raw(org, PriceList, name="Wholesale", is_default=True)
    with pytest.raises(IntegrityError), transaction.atomic():
        save(org, PriceList, name="base")  # names unique, case ignored
    with pytest.raises(ItemsError) as error:
        save(org, PriceList, name="Euro", currency="EU")
    assert codes(error) == {"currency": ["inventory.pricelist.currency"]}
    with org_context(org):
        us.make_default()
    base.refresh_from_db()
    assert (base.is_default, us.is_default) == (False, True)


def test_overlapping_validity_is_rejected(org: Organisation, chair: Item) -> None:
    wholesale = save(org, PriceList, name="Wholesale")
    entry = {"price_list": wholesale, "item": chair}
    save(org, PriceListItem, **entry, price=Decimal("104"), valid_from=JAN, valid_to=JUN)
    for dates in (
        {"valid_from": JUN, "valid_to": DEC},  # shares 30 Jun
        {"valid_from": None, "valid_to": JAN},  # open start reaching 1 Jan
        {"valid_from": dt.date(2027, 3, 1), "valid_to": None},  # open end
        {},  # always valid
    ):
        with pytest.raises(ItemsError) as error:
            save(org, PriceListItem, **entry, price=Decimal("99"), **dates)
        assert codes(error) == {"valid_from": ["inventory.price.overlap"]}
        # The database refuses the same row on its own (exclusion constraint).
        raw(org, PriceListItem, **entry, price=Decimal("99"), **dates)
    assert (
        "Wholesale already has a price for CH-100 from a quantity of 1, valid 1 Jan 2027 to "
        in (str(error.value))
    )
    # Back-to-back periods, quantity breaks and other lists or items are fine.
    save(org, PriceListItem, **entry, price=Decimal("99"), valid_from=dt.date(2027, 7, 1))
    save(org, PriceListItem, **entry, price=Decimal("95"), min_qty=Decimal("10"))
    save(org, PriceListItem, price_list=save(org, PriceList, name="Retail"), item=chair, price=1)
    with org_context(org):
        assert chair.price_list_entries.count() == 4


def test_entry_values_are_checked(org: Organisation, chair: Item) -> None:
    wholesale = save(org, PriceList, name="Wholesale")
    entry = {"price_list": wholesale, "item": chair}
    for fields, field, code in (
        ({"price": Decimal("-1")}, "price", "inventory.price.negative"),
        ({"price": 1, "min_qty": Decimal("0")}, "min_qty", "inventory.price.min_qty"),
        ({"price": 1, "valid_from": JUN, "valid_to": JAN}, "valid_to", "inventory.price.range"),
    ):
        with pytest.raises(ItemsError) as error:
            save(org, PriceListItem, **entry, **fields)
        assert codes(error) == {field: [code]}
        raw(org, PriceListItem, **entry, **fields)


def test_contact_price_list_one_per_customer(org: Organisation) -> None:
    wholesale = save(org, PriceList, name="Wholesale", currency="USD")
    cafe = customer(org)  # a CAD customer on a USD list: allowed (R-01 converts)
    save(org, ContactPriceList, contact=cafe, price_list=wholesale)
    with pytest.raises(IntegrityError), transaction.atomic():
        save(org, ContactPriceList, contact=cafe, price_list=save(org, PriceList, name="Retail"))
    supplier = customer(org, "Laurentian Woodworks", roles=["supplier"])
    with pytest.raises(ItemsError) as error:
        save(org, ContactPriceList, contact=supplier, price_list=wholesale)
    assert codes(error) == {"contact": ["inventory.price.not_customer"]}
    with org_context(org):
        assert cafe.price_list_assignments.get().price_list == wholesale


def test_customer_prices_never_overlap(org: Organisation, chair: Item) -> None:
    cafe = customer(org, currency="USD")
    made = save(org, CustomerItemPrice, contact=cafe, item=chair, price=Decimal("115"))
    assert made.currency == "USD"  # the customer's currency by default
    with pytest.raises(ItemsError) as error:
        save(org, CustomerItemPrice, contact=cafe, item=chair, price=Decimal("110"), valid_from=JAN)
    assert codes(error) == {"valid_from": ["inventory.price.overlap"]}
    assert "Maple Café already has a price for CH-100" in str(error.value)
    raw(org, CustomerItemPrice, contact=cafe, item=chair, price=1, currency="CAD", valid_from=JAN)
    save(org, CustomerItemPrice, contact=cafe, item=chair, price=Decimal("99"), min_qty=12)
    save(org, CustomerItemPrice, contact=customer(org, "Birchwood Inn"), item=chair, price=120)


def test_price_lists_are_scoped_to_their_organisation(org: Organisation, chair: Item) -> None:
    other = Organisation.objects.create(name="Birch Garage Inc.")
    theirs = save(other, PriceList, name="Wholesale")
    mine = save(org, PriceList, name="Wholesale")  # the same name elsewhere: fine
    with pytest.raises(ItemsError) as error:
        save(org, PriceListItem, price_list=theirs, item=chair, price=1)
    assert codes(error) == {"price_list": ["inventory.price.list"]}
    with pytest.raises(ItemsError) as error:
        save(org, ContactPriceList, contact=customer(org), price_list=theirs)
    assert codes(error) == {"price_list": ["inventory.price.list"]}
    with pytest.raises(ItemsError) as error:
        save(org, CustomerItemPrice, contact=customer(other), item=chair, price=1)
    assert codes(error) == {"contact": ["inventory.price.not_customer"]}
    with pytest.raises(TenantContextMissing):
        list(PriceList.objects.all())
    with org_context(org):
        assert list(PriceList.objects.values_list("pk", flat=True)) == [mine.pk]
    with org_context(other):
        for model in (PriceList, PriceListItem, ContactPriceList, CustomerItemPrice):
            row = make_row(model, other)  # the tenant sweep can make every model
            assert isinstance(row, model) and row.organisation_id == other.pk
    with ordinary_role():
        assert raw_count("items_pricelist") == 0
        with org_context(org):
            assert raw_count("items_pricelist") == 1
            assert raw_count("items_customeritemprice") == 0
