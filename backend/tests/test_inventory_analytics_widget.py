"""H-09-T11 (API side) — the dashboard tile "Top 5 items by margin" (K-05 widget
``top_items_by_margin``): this month's margin ranking from the best-sellers service, its top
five, the total and the link; zeros without sales (the tile's 0 state); in the library, answered
by the dashboard API and gated (402) without the Inventory product."""

from __future__ import annotations

import datetime as dt

import pytest
from django.test import Client

from numo9.dashboard.data import widget_data
from numo9.dashboard.widgets import LIBRARY
from numo9.inventory.analytics_widget import top_items_by_margin
from numo9.tenancy.models import Organisation
from tests.analytics_helpers import ranking_books
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db


def test_top_items_by_margin_this_month() -> None:
    books = ranking_books()
    body = top_items_by_margin(books["org"], dt.date(2026, 11, 30))
    assert body["period"] == {"from": "2026-11-01", "to": "2026-11-30"}
    assert [(i["rank"], i["item"]["code"], i["margin"], i["movement"]) for i in body["items"]] == [
        (1, "CH-100", "375.00", 1),
        (2, "TB-200", "110.00", 1),
        (3, "LMP-30", "54.00", -2),
    ]
    assert body["count"] == 3 and body["total_margin"] == "539.00"
    assert body["href"].endswith("/inventory/analytics/best-sellers?metric=margin")


def test_zero_state_library_and_api() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    owner = people(org)["owner"]
    widget = LIBRARY["top_items_by_margin"]
    assert widget.feature == "inventory.analytics.read"
    assert str(widget.name) == "Top 5 items by margin"
    body = widget_data("top_items_by_margin", org, owner, today=dt.date(2026, 11, 30))
    assert (body["items"], body["count"], body["total_margin"]) == ([], 0, "0.00")
    client = Client()
    client.force_login(owner)
    answer = client.get(f"/api/v1/o/{org.public_id}/dashboard/widgets/top_items_by_margin")
    assert answer.status_code == 200 and answer.json()["widget"] == "top_items_by_margin"


def test_gated_without_the_inventory_product() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    owner = people(org)["owner"]
    package("inventory", ["accounting", "inventory"], "Inventory plus")
    subscribe(org, package("starter", ["accounting", "tax"], "Starter"))
    client = Client()
    client.force_login(owner)
    gated = client.get(f"/api/v1/o/{org.public_id}/dashboard/widgets/top_items_by_margin")
    assert gated.status_code == 402 and gated.json()["code"] == "dashboard.widget.gated"
