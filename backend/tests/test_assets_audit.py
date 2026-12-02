"""I-01-T15 — audit-log hooks of the register: an asset's creation, edits (old and new values),
registration and asset-type changes are in the audit log with their field diffs and readable
labels; ``?scope=assets`` lists the register's history; a split bill line is one audit batch."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.assets.from_bill import create_from_bill_line
from numo9.audit.models import AuditEvent
from numo9.tenancy.context import org_context

from .asset_helpers import asset_books, posted_asset_bill

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    books: dict[str, Any] = asset_books()
    client = Client()
    client.force_login(books["owner"])
    org = books["org"]
    books.update(
        client=client,
        assets=f"/api/v1/o/{org.public_id}/assets",
        audit=f"/api/v1/o/{org.public_id}/audit/events",
    )
    return books


def call(client: Client, method: str, url: str, data: Any = None) -> Any:
    if method == "get":
        response = client.get(url, data or {})
    else:
        response = getattr(client, method)(url, data or {}, content_type="application/json")
    assert response.status_code in (200, 201), response.content
    return response.json()


def test_edit_of_cost_shows_old_and_new_in_history(ctx: dict[str, Any]) -> None:
    c = ctx["client"]
    asset = call(
        c,
        "post",
        ctx["assets"],
        {
            "name": "Reception desk",
            "asset_type": str(ctx["furniture"].public_id),
            "cost": "10000.00",
            "purchase_date": "2026-07-01",
            "cca_class_no": "8",
        },
    )
    url = f"{ctx['assets']}/{asset['id']}"
    call(c, "patch", url, {"cost": "9500.00", "location": "Front office"})
    call(c, "post", f"{url}/register", {})
    rows = call(
        c,
        "get",
        ctx["audit"],
        {"object_type": "assets.FixedAsset", "object_id": asset["id"]},
    )["results"]
    actions = {r["action"]: r for r in rows}
    created = actions["assets.fixedasset.created"]
    assert created["record"]["type"] == "assets.FixedAsset"
    edits = [r for r in rows if r["action"] == "assets.fixedasset.updated"]
    cost = next(ch for r in edits for ch in r["changes"] if ch["field"] == "cost")
    assert (cost["old"], cost["new"]) == ("10000.00", "9500.00")
    assert cost["label"].lower() == "cost"
    status = next(ch for r in edits for ch in r["changes"] if ch["field"] == "status")
    assert (status["old"], status["new"]) == ("draft", "registered")
    assert actions["assets.fixed_asset.registered"]["action_label"] == "Asset registered"
    scoped = call(c, "get", ctx["audit"], {"scope": "assets"})["results"]
    assert {r["record"]["type"] for r in scoped} == {"assets.FixedAsset", "assets.AssetType"}


def test_split_line_is_one_audit_batch(ctx: dict[str, Any]) -> None:
    bill = posted_asset_bill(ctx, [("1", "900.00")])
    with org_context(ctx["org"]):
        line = bill.lines.get()
    assets = create_from_bill_line(line, ctx["owner"], count=3)
    with org_context(ctx["org"]):
        events = AuditEvent.objects.filter(
            object_type="assets.FixedAsset",
            object_id__in=[str(a.public_id) for a in assets],
            action="assets.fixedasset.created",
        )
        batches = {e.batch_id for e in events}
        summary = AuditEvent.objects.get(action="audit.batch", batch_id__in=batches)
    assert len(events) == 3 and len(batches) == 1 and None not in batches
    assert summary.object_label.startswith("Assets created from bill")
    created = events.first()
    assert created is not None and "source_bill_line" in created.changes
