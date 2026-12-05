"""L-03-T06 — period lock: a sheet of a locked GL period is read-only (API).

Acceptance: a locked-period sheet is read-only with the unlock hint (every change 409
sheets.workbook.locked; the workbook says read_only with the lock's reason). Also: unlocking makes
it editable again, an advisers-only lock lets advisers through, a later or missing period end is
never locked, versions and restore-as-copy stay available, refresh doesn't store values.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.depreciation_helpers import lock
from tests.journal_helpers import people
from tests.sheet_helpers import first_sheet, workbook

pytestmark = pytest.mark.django_db

DEC = {"period_start": dt.date(2026, 12, 1), "period_end": dt.date(2026, 12, 31)}


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    who = people(org)
    book = workbook(org, "Lead schedule — Dec 2026", **DEC)
    sheet = first_sheet(book)
    clients = {}
    for key in ("owner", "adviser"):
        clients[key] = Client()
        clients[key].force_login(who[key])
    base = f"/api/v1/o/{org.public_id}/sheets/{book.public_id}"
    tab = f"{base}/tabs/{sheet.public_id}"
    return {"org": org, "book": book, "clients": clients, "base": base, "tab": tab, **who}


def call(ctx: dict[str, Any], method: str, url: str, data: Any = None, who: str = "owner") -> Any:
    client = ctx["clients"][who]
    if method == "get":
        return client.get(url)
    return getattr(client, method)(url, data or {}, content_type="application/json")


def patch(ctx: dict[str, Any], who: str = "owner") -> Any:
    body = {"base_version": 0, "changes": [{"cell": "A1", "set": 1}]}
    return call(ctx, "post", f"{ctx['tab']}/patch", body, who)


def test_a_locked_period_sheet_is_read_only_with_the_unlock_hint(ctx: dict[str, Any]) -> None:
    gl_lock = lock(ctx["org"], dt.date(2026, 12, 31))
    body = call(ctx, "get", ctx["base"]).json()
    assert body["read_only"] is True
    assert body["lock"]["kind"] == "lock" and body["lock"]["date"] == "2026-12-31"
    assert "General ledger lock date is 2026-12-31" in body["lock"]["message"]

    refused = [
        patch(ctx),
        call(ctx, "patch", ctx["tab"], {"name": "Renamed"}),
        call(ctx, "post", f"{ctx['base']}/tabs", {"name": "Notes"}),
        call(ctx, "delete", ctx["tab"]),
        call(ctx, "patch", ctx["base"], {"period_end": "2027-01-31"}),
        call(ctx, "delete", ctx["base"]),
        call(ctx, "post", f"{ctx['base']}/signoff", {"role": "prepared"}),
    ]
    for response in refused:
        assert response.status_code == 409, response.content
        assert response.json()["code"] == "sheets.workbook.locked"
    detail = refused[0].json()["detail"]
    assert detail.startswith("This sheet's period is locked, so it's read-only:")
    assert detail.endswith("unlock the period in Settings › Lock dates.")

    # reading, versions and restoring a copy stay available; refresh stores nothing
    assert call(ctx, "get", ctx["tab"]).status_code == 200
    point = call(ctx, "post", f"{ctx['base']}/versions", {"note": "Locked state"})
    assert point.status_code == 201
    copy = call(ctx, "post", f"{ctx['base']}/versions/{point.json()['id']}/restore")
    assert copy.status_code == 201
    assert call(ctx, "post", f"{ctx['base']}/refresh").status_code == 200

    with org_context(ctx["org"]):
        LockDate.objects.filter(pk=gl_lock.pk).update(date=dt.date(2026, 11, 30))
    assert call(ctx, "get", ctx["base"]).json()["read_only"] is False
    assert patch(ctx).status_code == 200


def test_an_advisers_only_lock_lets_advisers_edit(ctx: dict[str, Any]) -> None:
    lock(ctx["org"], dt.date(2026, 12, 31), level="advisers_only")
    assert patch(ctx).status_code == 409
    assert call(ctx, "get", ctx["base"], who="adviser").json()["read_only"] is False
    assert patch(ctx, "adviser").status_code == 200


def test_sheets_outside_the_locked_period_stay_editable(ctx: dict[str, Any]) -> None:
    lock(ctx["org"], dt.date(2026, 11, 30))
    assert patch(ctx).status_code == 200
    undated = workbook(ctx["org"], "Notes")
    body = call(ctx, "get", f"/api/v1/o/{ctx['org'].public_id}/sheets/{undated.public_id}")
    assert body.json()["read_only"] is False and body.json()["lock"] is None
