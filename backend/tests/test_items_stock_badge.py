"""H-03-T12 — the items list's stock badge reads the stock levels: a tracked item shows on hand
over every location ("0" before any movement), services and untracked goods show none."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.test import Client

from numo9.inventory.stock import StockLevelService
from numo9.items.models import Item
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import location, tracked_item
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db


def test_list_and_detail_badge_show_on_hand() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    client = Client()
    client.force_login(people(org)["owner"])
    chair = tracked_item(org)
    tracked_item(org, "TB-200", name="Maple table")
    with org_context(org):
        Item(organisation=org, code="SV-1", name="Delivery", type="service").save()
        StockLevelService.apply(Decimal("6"), chair, location(org, "MAIN", "Main"))
        StockLevelService.apply(Decimal("2.5"), chair, location(org, "MTL", "Montréal"))
    url = f"/api/v1/o/{org.public_id}/inventory/items"
    rows = {r["code"]: r["on_hand"] for r in client.get(url).json()["results"]}
    assert rows == {"CH-100": "8.5", "TB-200": "0", "SV-1": None}
    assert client.get(f"{url}/{chair.public_id}").json()["on_hand"] == "8.5"
