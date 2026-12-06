"""W-01-T11 — keyset cursor pagination and the shared filters: pages never skip or repeat rows
while rows are inserted or deleted between pages (new rows appear on later pages), the cursor is
opaque and signed (tampered or used with other filters → 400 invalid_cursor), ``limit`` is
1–200, ``updated_since`` pages by (updated_at, id), ``status`` and ``contact_id`` are validated."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.tenancy.context import org_context
from tests.public_api_helpers import bearer, issue_key, org_and_owner
from tests.testapp.models import Widget

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.public_api_pagination_urls")]

URL = "/api/public/v1/widgets"


@pytest.fixture
def ctx() -> dict[str, Any]:
    org, _ = org_and_owner()
    _key, plain = issue_key(org)
    with org_context(org):
        rows = [Widget.objects.create(organisation=org, label=f"blue {n}") for n in range(5)]
    other, _ = org_and_owner("Other Co.", "eve@other.ca")
    with org_context(other):
        Widget.objects.create(organisation=other, label="blue other")
    return {"org": org, "plain": plain, "rows": rows}


def get(ctx: dict[str, Any], **params: Any) -> Any:
    return Client().get(URL, params, headers=bearer(ctx["plain"]))


def test_stable_pages_under_inserts_and_deletes(ctx: dict[str, Any]) -> None:
    org, rows = ctx["org"], ctx["rows"]
    first = get(ctx, limit=2).json()
    assert [w["label"] for w in first["data"]] == ["blue 0", "blue 1"]
    assert first["has_more"] is True and first["next_cursor"]
    with org_context(org):
        added = Widget.objects.create(organisation=org, label="blue new")
        Widget.objects.filter(pk=rows[2].pk).delete()  # deleted before it was seen
        Widget.objects.filter(pk=rows[0].pk).delete()  # deleted after it was seen
    seen = [w["label"] for w in first["data"]]
    cursor = first["next_cursor"]
    while cursor:
        page = get(ctx, limit=2, cursor=cursor).json()
        seen += [w["label"] for w in page["data"]]
        cursor = page["next_cursor"]
        assert page["has_more"] is bool(cursor)
    assert seen == ["blue 0", "blue 1", "blue 3", "blue 4", added.label]
    assert len(seen) == len(set(seen))  # nothing twice, other organisation never


def test_limit_bounds_and_default(ctx: dict[str, Any]) -> None:
    body = get(ctx).json()
    assert len(body["data"]) == 5 and body["has_more"] is False and body["next_cursor"] is None
    for bad in ("0", "201", "x"):
        response = get(ctx, limit=bad)
        assert response.status_code == 400 and list(response.json()["errors"]) == ["limit"]


def test_cursor_is_signed_and_bound_to_the_filters(ctx: dict[str, Any]) -> None:
    cursor = get(ctx, limit=2).json()["next_cursor"]
    tampered = get(ctx, limit=2, cursor=cursor[:-3] + "abc")
    assert tampered.status_code == 400 and tampered.json()["code"] == "invalid_cursor"
    other_filters = get(ctx, limit=2, cursor=cursor, status="blue")
    assert other_filters.status_code == 400 and other_filters.json()["code"] == "invalid_cursor"


def test_updated_since_pages_by_change_time(ctx: dict[str, Any]) -> None:
    org, rows = ctx["org"], ctx["rows"]
    base = timezone.now() - timedelta(days=10)
    with org_context(org):
        for n, row in enumerate(rows):
            Widget.objects.filter(pk=row.pk).update(updated_at=base + timedelta(days=n))
        # The oldest row changes again now: it moves to the end of a sync.
        Widget.objects.filter(pk=rows[0].pk).update(updated_at=timezone.now())
    since = (base + timedelta(days=2)).date().isoformat()
    first = get(ctx, limit=2, updated_since=since).json()
    assert [w["label"] for w in first["data"]] == ["blue 2", "blue 3"]
    second = get(ctx, limit=2, updated_since=since, cursor=first["next_cursor"]).json()
    assert [w["label"] for w in second["data"]] == ["blue 4", "blue 0"]
    assert second["has_more"] is False
    for value in ("yesterday", "0435-11-29T10:45:18-19:45", "2026-13-45"):
        bad = get(ctx, updated_since=value)  # found by the contract tests: no 500 on odd input
        assert bad.status_code == 400 and list(bad.json()["errors"]) == ["updated_since"]


def test_status_and_contact_filters(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        Widget.objects.create(organisation=ctx["org"], label="red 1")
    assert [w["label"] for w in get(ctx, status="red").json()["data"]] == ["red 1"]
    unknown = get(ctx, status="green")
    assert unknown.status_code == 400
    assert "blue, red" in unknown.json()["errors"]["status"][0]["message"]
    no_contact = get(ctx, contact_id="7d0c1c1e-0000-4000-8000-000000000000")
    assert no_contact.status_code == 400 and list(no_contact.json()["errors"]) == ["contact_id"]
