"""H-01-T16 — the items list's saved views: ``inventory.items`` is a known list of the list
views API (D-09-T03), so a view of the items list can be saved and listed."""

from __future__ import annotations

import pytest
from django.test import Client

from numo9.tenancy.models import Organisation
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db


def test_a_view_of_the_items_list_can_be_saved() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/views"
    made = client.post(
        base,
        {
            "list": "inventory.items",
            "name": "Tracked chairs",
            "filters": {"type": "tracked", "q": "chair"},
            "columns": ["code", "name", "stock"],
            "sort": ["name"],
            "density": "compact",
        },
        content_type="application/json",
    )
    assert made.status_code == 201, made.content
    listed = client.get(base, {"list": "inventory.items"}).json()
    assert [v["name"] for v in listed] == ["Tracked chairs"]
    assert listed[0]["filters"] == {"type": "tracked", "q": "chair"}
