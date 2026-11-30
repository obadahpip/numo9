"""H-01-T24 — acceptance of the items catalog (Project_Phases.md, gap-18):

- SKU unique in the organisation (case and spaces ignored; another organisation may reuse it);
- services never affect stock — written now, enabled by H-04-T14 when stock movements exist
  (skip-until marker below);
- a price list applies per contact: the customer on Wholesale gets the wholesale price, another
  customer the default list's, a customer with their own price gets that — through the API the
  document grid calls.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.test import Client

from numo9.items.models import (
    ContactPriceList,
    CustomerItemPrice,
    Item,
    ItemsError,
    PriceList,
    PriceListItem,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.contact_helpers import contact
from tests.journal_helpers import people

pytestmark = [pytest.mark.django_db, pytest.mark.gap("gap-18")]


def make(org: Organisation, code: str, **fields: Any) -> Item:
    with org_context(org):
        item = Item(organisation=org, code=code, name=f"Item {code}", **fields)
        item.save()
        return item


def test_sku_unique_per_organisation_case_ignored() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    other = Organisation.objects.create(name="Birch Bakery Co.")
    make(org, "CH-100", sku="CH-100-OAK")
    with pytest.raises(ItemsError) as refused:
        make(org, "CH-101", sku=" ch-100-oak ")
    assert "sku" in refused.value.error_dict
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Item.objects.bulk_create(
            [Item(organisation=org, code="CH-102", name="Raw insert", sku="Ch-100-Oak")]
        )
    assert make(other, "CH-100", sku="CH-100-OAK").sku == "CH-100-OAK"


@pytest.mark.skip(reason="skip-until H-04-T14: stock movements arrive with H-04")
def test_services_never_affect_stock() -> None:  # pragma: no cover - enabled by H-04-T14
    from numo9.inventory.models import StockMovement  # type: ignore[import-not-found]

    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    service = make(org, "SV-1", type="service")
    with org_context(org):
        assert not StockMovement.objects.filter(item=service).exists()


def test_price_list_applies_per_contact() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    client = Client()
    client.force_login(people(org)["owner"])
    chair = make(org, "CH-100", sales_price=Decimal("150"))
    with org_context(org):
        base = PriceList(organisation=org, name="Retail", is_default=True)
        base.save()
        wholesale = PriceList(organisation=org, name="Wholesale")
        wholesale.save()
        for price_list, price in ((base, "145"), (wholesale, "120")):
            PriceListItem(
                organisation=org, price_list=price_list, item=chair, price=Decimal(price)
            ).save()
        trade = contact(org, "Maple Café")
        walk_in = contact(org, "Walk-in customer")
        vip = contact(org, "Birch Bakery")
        ContactPriceList(organisation=org, contact=trade, price_list=wholesale).save()
        ContactPriceList(organisation=org, contact=vip, price_list=wholesale).save()
        CustomerItemPrice(organisation=org, contact=vip, item=chair, price=Decimal("110")).save()
    url = f"/api/v1/o/{org.public_id}/inventory/prices/resolve"

    def price_for(who: Any) -> tuple[str, str]:
        body = client.get(url, {"item": str(chair.public_id), "contact": str(who.public_id)}).json()
        return body["price"]["price"], body["price"]["source"]

    assert price_for(trade)[0] == "120.0000"
    assert price_for(walk_in)[0] == "145.0000"
    assert price_for(vip)[0] == "110.0000"
    assert len({price_for(trade)[1], price_for(walk_in)[1], price_for(vip)[1]}) == 3
