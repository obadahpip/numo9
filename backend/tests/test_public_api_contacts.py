"""W-01-T13 — contacts through the public API: create, read with ETag, non-destructive PATCH
(people and addresses merged, nothing removed), If-Match 412, and upsert by external id —
re-upserting the same body makes **0 changes** (no save, no audit event, same updated_at)."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.contacts.models import Contact
from numo9.tenancy.context import org_context
from tests.public_api_helpers import bearer, issue_key, org_and_owner

pytestmark = pytest.mark.django_db

BASE = "/api/public/v1/contacts"

UPSERT = {
    "display_name": "Northwind Traders",
    "roles": ["customer"],
    "currency": "CAD",
    "people": [{"first_name": "Ana", "last_name": "Silva", "email": "ana@northwind.ca"}],
    "addresses": [
        {
            "kind": "billing",
            "line1": "1 King St W",
            "city": "Toronto",
            "province": "ON",
            "postal_code": "M5H 1A1",
            "country": "CA",
        }
    ],
}


@pytest.fixture
def ctx() -> dict[str, Any]:
    org, owner = org_and_owner()
    _key, plain = issue_key(org, ["accounting:read", "accounting:write"], created_by=owner)
    return {"org": org, "owner": owner, "plain": plain, "client": Client()}


def call(ctx: dict[str, Any], verb: str, path: str = "", body: Any = None, **headers: str) -> Any:
    method = getattr(ctx["client"], verb)
    kwargs: dict[str, Any] = {"headers": {**bearer(ctx["plain"]), **headers}}
    if body is not None:
        kwargs.update(data=body, content_type="application/json")
    return method(f"{BASE}{path}", **kwargs)


def test_create_read_list(ctx: dict[str, Any]) -> None:
    created = call(ctx, "post", body={"display_name": "Acme Ltd", "roles": ["supplier"]})
    assert created.status_code == 201, created.content
    body = created.json()
    assert body["display_name"] == "Acme Ltd" and body["number"]  # numbered by the app's rules
    assert created["ETag"].startswith('"t')
    detail = call(ctx, "get", f"/{body['id']}")
    assert detail.json()["id"] == body["id"] and detail["ETag"] == created["ETag"]
    listed = call(ctx, "get", "?role=supplier").json()
    assert [c["id"] for c in listed["data"]] == [body["id"]]
    refused = call(ctx, "post", body={"roles": ["customer"]})
    assert refused.status_code == 400 and "display_name" in refused.json()["errors"]
    with org_context(ctx["org"]):
        contact = Contact.objects.get(public_id=body["id"])
    assert contact.created_by == ctx["owner"]


def test_upsert_creates_then_re_upsert_changes_nothing(ctx: dict[str, Any]) -> None:
    first = call(ctx, "put", "/external/crm-1001", UPSERT)
    assert first.status_code == 201, first.content
    assert first.json()["changes"] == ["created"] and first.json()["external_id"] == "crm-1001"
    with org_context(ctx["org"]):
        contact = Contact.objects.get(external_id="crm-1001")
        stamp = contact.updated_at
        events = AuditEvent.objects.count()
    again = call(ctx, "put", "/external/crm-1001", UPSERT)
    assert again.status_code == 200 and again.json()["changes"] == []
    assert again["ETag"] == first["ETag"]
    with org_context(ctx["org"]):
        assert Contact.objects.filter(external_id="crm-1001").count() == 1
        assert Contact.objects.get(pk=contact.pk).updated_at == stamp
        assert AuditEvent.objects.count() == events  # nothing written
        assert contact.people.filter(deleted_at__isnull=True).count() == 1
        assert contact.addresses.filter(deleted_at__isnull=True).count() == 1
    changed = call(ctx, "put", "/external/crm-1001", {**UPSERT, "legal_name": "Northwind Inc."})
    assert changed.status_code == 200 and changed.json()["changes"] == ["legal_name"]


def test_patch_is_non_destructive(ctx: dict[str, Any]) -> None:
    contact = call(ctx, "put", "/external/crm-7", UPSERT).json()
    tag = call(ctx, "get", f"/{contact['id']}")["ETag"]
    patch = {
        "people": [{"first_name": "Ben", "last_name": "Ode", "email": "ben@northwind.ca"}],
        "addresses": [
            {
                "kind": "shipping",
                "line1": "9 Dock Rd",
                "city": "Hamilton",
                "province": "ON",
                "country": "CA",
            }
        ],
    }
    response = call(ctx, "patch", f"/{contact['id']}", patch, **{"If-Match": tag})
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["display_name"] == "Northwind Traders"  # not sent → unchanged
    assert {p["email"] for p in body["people"]} == {"ana@northwind.ca", "ben@northwind.ca"}
    assert {a["kind"] for a in body["addresses"]} == {"billing", "shipping"}
    assert sorted(body["changes"]) == ["addresses[0]", "people[0]"]
    # Updating a person by email changes that person only.
    by_email = call(
        ctx,
        "patch",
        f"/{contact['id']}",
        {"people": [{"email": "ANA@northwind.ca", "job_title": "Buyer"}]},
    ).json()
    titles = {p["email"]: p["job_title"] for p in by_email["people"]}
    assert titles == {"ana@northwind.ca": "Buyer", "ben@northwind.ca": ""}


def test_stale_if_match_is_412(ctx: dict[str, Any]) -> None:
    contact = call(ctx, "post", body={"display_name": "Acme Ltd", "roles": ["customer"]}).json()
    tag = call(ctx, "get", f"/{contact['id']}")["ETag"]
    assert (
        call(
            ctx, "patch", f"/{contact['id']}", {"legal_name": "Acme"}, **{"If-Match": tag}
        ).status_code
        == 200
    )
    stale = call(ctx, "patch", f"/{contact['id']}", {"legal_name": "Acme 2"}, **{"If-Match": tag})
    assert stale.status_code == 412
    assert stale.json()["code"] == "precondition_failed" and stale.json()["etag"] != tag
    upsert_stale = call(
        ctx,
        "put",
        "/external/none-yet",
        {"display_name": "X", "roles": ["customer"]},
        **{"If-Match": tag},
    )
    assert upsert_stale.status_code == 201, upsert_stale.content  # creation ignores If-Match


def test_writes_need_the_write_scope(ctx: dict[str, Any]) -> None:
    _key, read_only = issue_key(ctx["org"], ["accounting:read"])
    response = Client().post(
        BASE,
        {"display_name": "X", "roles": ["customer"]},
        content_type="application/json",
        headers=bearer(read_only),
    )
    assert response.status_code == 403 and response.json()["code"] == "scope_missing"
