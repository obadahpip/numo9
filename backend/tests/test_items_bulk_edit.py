"""H-01-T22 — bulk edit of items: a job over 1,000 items sets their category with one result per
item; items already in it are skipped; an item whose own rule refuses the change fails alone
with its reason; archive works in bulk; the API starts the job (202) and shows its rows to its
starter only; bad selections are refused before any job starts."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.items.bulk_edit import apply_bulk
from numo9.items.models import Item, ItemStatus
from numo9.jobs.models import JobRun
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import category
from tests.journal_helpers import people
from tests.ledger_helpers import account

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    with org_context(org):
        chairs = category(org, "Chairs")
        Item.objects.bulk_create(
            [Item(organisation=org, code=f"IT-{n:04d}", name=f"Item {n}") for n in range(1000)]
        )
    return {
        "org": org,
        "who": who,
        "client": client,
        "chairs": chairs,
        "base": f"/api/v1/o/{org.public_id}/inventory/items/bulk",
    }


def ids(org: Organisation, n: int | None = None) -> list[str]:
    with org_context(org):
        found = [str(i) for i in Item.objects.order_by("code").values_list("public_id", flat=True)]
    return found[:n] if n else found


def test_1000_items_get_a_category_with_a_result_per_item(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    with org_context(org):
        first = Item.objects.order_by("code").first()
        assert first is not None
        first.category = ctx["chairs"]
        first.save()
        result = apply_bulk("category", ids(org), {"category": str(ctx["chairs"].public_id)})
        assert Item.objects.filter(category=ctx["chairs"]).count() == 1000
    assert result["counts"] == {"succeeded": 999, "skipped": 1, "failed": 0}
    assert len(result["rows"]) == 1000
    assert result["rows"][1]["changes"]["category"][1] == "Chairs"


def test_a_refused_item_fails_alone(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    with org_context(org):
        stock = account(org, "1500", "Inventory", "inventory")
        result = apply_bulk("accounts", ids(org, 2), {"inventory_account": str(stock.public_id)})
    # services can't hold an inventory account (the item's own rule)
    assert result["counts"]["failed"] == 2
    assert result["rows"][0]["outcome"] == "failed" and result["rows"][0]["message"]


def test_archive_in_bulk(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    with org_context(org):
        result = apply_bulk("archive", ids(org, 3), {})
        assert Item.objects.filter(status=ItemStatus.ARCHIVED).count() == 3
    assert result["counts"]["succeeded"] == 3


def test_the_api_starts_the_job_and_shows_it_to_its_starter(ctx: dict[str, Any]) -> None:
    client = ctx["client"]
    started = client.post(
        ctx["base"],
        {"action": "archive", "items": ids(ctx["org"], 5)},
        content_type="application/json",
    )
    assert started.status_code == 202, started.content
    job = started.json()
    assert job["status"] == "queued" and job["done"] is False
    with org_context(ctx["org"]):
        run = JobRun.objects.get(public_id=job["id"])
        run.result = apply_bulk("archive", run.payload["items"], {})
        run.status = "succeeded"
        run.save()
    shown = client.get(f"{ctx['base']}/{job['id']}").json()
    assert shown["done"] is True and shown["counts"]["succeeded"] == 5
    assert len(shown["rows"]) == 5
    other = Client()
    other.force_login(ctx["who"]["adviser"])
    assert other.get(f"{ctx['base']}/{job['id']}").status_code in (403, 404)


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"action": "explode", "items": []}, "action"),
        ({"action": "category", "items": ["x"], "values": {"category": None}}, "items"),
        ({"action": "category", "items": []}, "values"),
    ],
)
def test_bad_selections_are_refused(ctx: dict[str, Any], body: dict[str, Any], field: str) -> None:
    refused = ctx["client"].post(ctx["base"], body, content_type="application/json")
    assert refused.status_code == 400
    assert field in refused.json()
