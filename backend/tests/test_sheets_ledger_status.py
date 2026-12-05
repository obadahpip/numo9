"""L-02-T09 — ledger status for the stale indicator: posting a journal makes the values stale.

Acceptance (backend half; the browser half is e2e/sheets-ledger.spec.ts): after a journal is
posted the version the browser holds is reported stale; Refresh all returns the new version,
which is then current. Also: no version given → not stale; another organisation's workbook 404.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.ledger_helpers import post_for_test
from tests.sheet_helpers import first_sheet, workbook
from tests.sheet_ledger_helpers import D, build_ledger

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    who = people(org)
    with org_context(org):
        ledger = build_ledger(org)
    book = workbook(org)
    client = Client()
    client.force_login(who["owner"])
    base = f"/api/v1/o/{org.public_id}/sheets/{book.public_id}"
    return {"org": org, "ledger": ledger, "book": book, "client": client, "base": base}


def status(ctx: dict[str, Any], version: str = "") -> dict[str, Any]:
    response = ctx["client"].get(f"{ctx['base']}/ledger-status", {"version": version})
    assert response.status_code == 200, response.content
    body: dict[str, Any] = response.json()
    return body


def test_posting_a_journal_makes_the_values_stale(ctx: dict[str, Any]) -> None:
    tab = first_sheet(ctx["book"])
    seen = ctx["client"].get(f"{ctx['base']}/tabs/{tab.public_id}").json()["ledger_version"]
    assert status(ctx, seen) == {"ledger_version": seen, "stale": False}
    acc = ctx["ledger"].acc
    with org_context(ctx["org"]):
        post_for_test(
            JournalSpec(
                date=dt.date(2026, 12, 15),
                lines=(
                    LineSpec(acc["rent"], debit=D("10.00")),
                    LineSpec(acc["cash"], credit=D("10.00")),
                ),
            )
        )
    now = status(ctx, seen)
    assert now["stale"] is True and now["ledger_version"] != seen
    refreshed = ctx["client"].post(f"{ctx['base']}/refresh").json()
    assert refreshed["ledger_version"] == now["ledger_version"]
    assert status(ctx, refreshed["ledger_version"])["stale"] is False


def test_without_a_version_nothing_is_stale(ctx: dict[str, Any]) -> None:
    assert status(ctx)["stale"] is False


def test_another_organisation_gets_404(ctx: dict[str, Any]) -> None:
    other = Organisation.objects.create(name="Birch Garage")
    mine = workbook(other, "Theirs")
    response = ctx["client"].get(
        f"/api/v1/o/{ctx['org'].public_id}/sheets/{mine.public_id}/ledger-status"
    )
    assert response.status_code == 404
