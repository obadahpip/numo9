"""T-01-T24 — mapping review API: build the decisions, page through them by kind and status,
bulk accept the 142 GIFI suggestions in one call with an audit record per decision; bulk accept
leaves retypes for one-by-one review; change one; permission data.import."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.journal_helpers import people
from tests.xero_import_helpers import fixture_batch

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Refined Interiors Inc.")
    batch = fixture_batch(
        org,
        {
            "chart_of_accounts": None,
            "tax_rates": None,
            "contacts": None,
            "items": None,
            "fixed_assets": None,
            "sales_invoices": None,
            "bills": None,
        },
    )
    client = Client()
    client.force_login(people(org)["owner"])
    url = f"/api/v1/o/{org.public_id}/imports/xero/batches/{batch.public_id}/decisions"
    built = client.post(f"{url}/build")
    assert built.status_code == 200, built.content
    return {"org": org, "batch": batch, "client": client, "url": url, "stats": built.json()}


def patch(ctx: dict[str, Any], body: dict[str, Any]) -> Any:
    return ctx["client"].patch(ctx["url"], body, content_type="application/json")


def test_build_counts(ctx: dict[str, Any]) -> None:
    decisions = ctx["stats"]["decisions"]
    assert decisions["account"]["pending"] == 143  # 142 accounts + the 820 split
    assert decisions["gifi"]["pending"] == 142 and ctx["stats"]["gifi_unmapped"] == 0
    assert decisions["tax"]["pending"] == 36 + 142
    assert decisions["contact"]["pending"] == 9  # 8 contacts + 1 duplicate pair
    assert decisions["item"]["pending"] == 4 and decisions["asset"]["pending"] == 6
    assert len(ctx["stats"]["register_differences"]) == 4


def test_paging_filters_and_search(ctx: dict[str, Any]) -> None:
    first = ctx["client"].get(ctx["url"], {"kind": "gifi", "limit": 50}).json()
    assert (first["count"], len(first["results"]), first["next_offset"], first["prev_offset"]) == (
        142,
        50,
        50,
        None,
    )
    last = ctx["client"].get(ctx["url"], {"kind": "gifi", "offset": 100, "limit": 50}).json()
    assert (len(last["results"]), last["next_offset"], last["prev_offset"]) == (42, None, 50)
    found = ctx["client"].get(ctx["url"], {"kind": "account", "q": "Inventory"}).json()
    assert [r["source_key"] for r in found["results"]] == ["1500"]
    assert found["results"][0]["one_by_one"] is True


def test_bulk_accept_142_gifi_in_one_call_audited(ctx: dict[str, Any]) -> None:
    answer = patch(ctx, {"action": "accepted", "kind": "gifi", "all_pending": True})
    assert answer.status_code == 200 and answer.json()["updated"] == 142
    with org_context(ctx["org"]):
        events = AuditEvent.objects.filter(
            object_type="xero_import.MappingDecision", action="xero_import.mappingdecision.updated"
        )
        assert events.count() == 142
    done = ctx["client"].get(ctx["url"], {"kind": "gifi", "decision": "accepted"}).json()
    assert done["count"] == 142 and done["counts"]["pending"] == 0


def test_retypes_left_for_one_by_one_and_change(ctx: dict[str, Any]) -> None:
    answer = patch(ctx, {"action": "accepted", "kind": "account", "all_pending": True})
    left = {d["source_key"] for d in answer.json()["left"]}
    assert {"1500", "1800", "820", "820:split", "960"} <= left
    assert answer.json()["updated"] == 143 - len(left)
    one = ctx["client"].get(ctx["url"], {"kind": "account", "q": "1500"}).json()["results"][0]
    changed = patch(
        ctx,
        {
            "action": "changed",
            "ids": [one["id"]],
            "final": {"subtype": "current_asset", "code": "1500"},
        },
    )
    assert changed.json()["results"][0]["final"] == {"subtype": "current_asset", "code": "1500"}
    accepted = patch(ctx, {"action": "accepted", "ids": [one["id"]]})
    assert accepted.json()["left"][0]["source_key"] == "1500"  # by id too: one by one is a click
    two = ctx["client"].get(ctx["url"], {"kind": "gifi", "limit": 2}).json()["results"]
    many = patch(
        ctx, {"action": "changed", "ids": [d["id"] for d in two], "final": {"gifi": "9270"}}
    )
    assert many.status_code == 400


def test_permission_and_bad_request(ctx: dict[str, Any]) -> None:
    employee = User.objects.create_user("emp@refined.example", name="Emp")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    client = Client()
    client.force_login(employee)
    assert client.get(ctx["url"]).status_code == 403
    assert patch(ctx, {"action": "accepted"}).status_code == 400
