"""FN-01-T13 — the loans list's saved views: ``finance.loans`` is a known list of the list views
API (D-09-T03), so a view of the loans list can be saved and listed."""

from __future__ import annotations

import pytest
from django.test import Client

from numo9.tenancy.models import Organisation
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db


def test_a_view_of_the_loans_list_can_be_saved() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/views"
    made = client.post(
        base,
        {
            "list": "finance.loans",
            "name": "Active vehicle loans",
            "filters": {"status": "active", "type": "vehicle"},
            "columns": ["reference", "contact", "balance", "next_payment", "status"],
            "sort": ["-nominal_annual_rate"],
            "density": "comfortable",
        },
        content_type="application/json",
    )
    assert made.status_code == 201, made.content
    listed = client.get(base, {"list": "finance.loans"}).json()
    assert [v["name"] for v in listed] == ["Active vehicle loans"]
    assert listed[0]["filters"] == {"status": "active", "type": "vehicle"}
