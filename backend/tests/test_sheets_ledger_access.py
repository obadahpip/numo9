"""L-02-T06 — permission filtering of the ledger functions (hidden accounts → #NOACCESS).

Acceptance: a restricted person gets #NOACCESS. Also: formulas using such a cell propagate it,
values stored or cached by someone with more permissions never reach the restricted person (tab
read, changes, refresh), GLTAX / ASSETNBV need their own permissions, a visibility rule hides
single accounts (a range containing one is #NOACCESS), a system scope sees everything.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client

from numo9.sheets.formula import recalculate
from numo9.sheets.formula.values import to_json
from numo9.sheets.ledger_functions import (
    ensure_scope,
    ledger_scope,
    register_visibility,
    unregister_visibility,
)
from numo9.sheets.models import CellData
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.sheet_helpers import first_sheet, workbook
from tests.sheet_ledger_helpers import Ledger, build_ledger, person_with

pytestmark = pytest.mark.django_db

NOACCESS = {"error": "#NOACCESS"}
YEAR = '"2026-01-01","2026-12-31"'
CELLS = {
    "A1": {"f": f'=GL("5000",{YEAR})'},
    "A2": {"f": "=A1*2"},
    "A3": {"f": f'=GLTAX("gst_hst",{YEAR})'},
    "A4": {"f": '=ASSETNBV("*","2026-12-31")'},
    "A5": {"f": "=1+1"},
}


@pytest.fixture
def ctx() -> Iterator[dict[str, Any]]:
    cache.clear()
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    who = people(org)
    with org_context(org):
        ledger = build_ledger(org)
    book = workbook(org)
    sheet = first_sheet(book)
    with org_context(org):
        CellData.objects.filter(worksheet=sheet).update(cells=CELLS)
    base = f"/api/v1/o/{org.public_id}/sheets/{book.public_id}"
    yield {"org": org, "ledger": ledger, "sheet": sheet, "base": base, **who}


def browser(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def read(ctx: dict[str, Any], user: Any) -> dict[str, Any]:
    response = browser(user).get(f"{ctx['base']}/tabs/{ctx['sheet'].public_id}")
    assert response.status_code == 200, response.content
    body: dict[str, Any] = response.json()
    return body


def test_a_restricted_person_gets_noaccess(ctx: dict[str, Any]) -> None:
    owner = read(ctx, ctx["owner"])  # fills the cache with the organisation's figures
    assert owner["values"]["A1"] == 2400 and owner["values"]["A2"] == 4800

    restricted = person_with(ctx["org"], ["accounting.sheets.view"])
    body = read(ctx, restricted)
    assert body["values"]["A1"] == NOACCESS
    assert body["values"]["A2"] == NOACCESS  # propagates
    assert body["values"]["A3"] == NOACCESS
    assert body["values"]["A4"] == NOACCESS
    assert body["values"]["A5"] == 2
    assert body["cells"]["A1"]["v"] == NOACCESS  # not the owner's stored value

    changes = browser(restricted).get(
        f"{ctx['base']}/tabs/{ctx['sheet'].public_id}/changes", {"since": 0}
    )
    assert changes.json()["values"]["A1"] == NOACCESS
    refreshed = browser(restricted).post(f"{ctx['base']}/refresh").json()
    assert refreshed["tabs"][0]["values"]["A1"] == NOACCESS


def test_each_function_needs_its_own_permission(ctx: dict[str, Any]) -> None:
    accounts_only = person_with(
        ctx["org"], ["accounting.sheets.view", "accounting.accounts.view"], "a@maple.ca"
    )
    body = read(ctx, accounts_only)
    assert body["values"]["A1"] == 2400
    assert body["values"]["A3"] == NOACCESS and body["values"]["A4"] == NOACCESS
    everything = person_with(
        ctx["org"],
        ["accounting.sheets.view", "accounting.accounts.view", "tax.returns.view", "assets.view"],
        "b@maple.ca",
    )
    body = read(ctx, everything)
    assert body["values"]["A3"] == 0 and body["values"]["A4"] == 0


def test_a_visibility_rule_hides_single_accounts(ctx: dict[str, Any]) -> None:
    ledger: Ledger = ctx["ledger"]
    rent = ledger.acc["rent"].pk

    def hide_rent(scope: Any, account: Any) -> bool:
        return bool(account.id != rent or scope.can("accounting.journals.post"))

    register_visibility(hide_rent)
    try:
        user = person_with(
            ctx["org"], ["accounting.sheets.view", "accounting.accounts.view"], "c@maple.ca"
        )
        sheet = {
            "A1": {"f": f'=GL("5000",{YEAR})'},
            "A2": {"f": f'=GL("5000:5999",{YEAR})'},
            "A3": {"f": f'=GL("5100:5999",{YEAR})'},
            "A4": {"f": '=TB("*","2026-12-31")'},
        }
        with org_context(ctx["org"]), ledger_scope(ctx["org"], user):
            found = recalculate({"Sheet1": sheet})
        values = {where: to_json(found[("Sheet1", where)]) for where in sheet}
        assert values == {"A1": NOACCESS, "A2": NOACCESS, "A3": 315.4, "A4": NOACCESS}
        with org_context(ctx["org"]), ledger_scope(ctx["org"], ctx["owner"]):
            found = recalculate({"Sheet1": sheet})
        assert to_json(found[("Sheet1", "A1")]) == 2400  # the owner may post journals
    finally:
        unregister_visibility(hide_rent)


def test_a_system_scope_sees_everything(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]), ensure_scope(ctx["org"]) as scope:
        assert scope.system
        found = recalculate({"Sheet1": dict(CELLS)})
    assert to_json(found[("Sheet1", "A1")]) == 2400
