"""L-01-T13 — API /api/v1/o/<org>/sheets: workbooks, tabs, patch; feature key accounting.sheets.

Acceptance: the tenant sweep passes over every sheets route (another organisation's workbook or
tab is a 404 on every verb). Also: create / list with search and filters / get / update / delete;
tabs add / rename (formulas follow) / move / freeze / column widths / delete (not the last);
the tab's cells with the server's values; autosave patches from two people (different cells both
saved, same cell a conflict) and their errors; changes since a version; permissions; the 402
naming Accounting; the OpenAPI schema.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.sheets.tabs import rename_references
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people
from tests.sheet_helpers import workbook

pytestmark = pytest.mark.django_db


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    return {
        "org": org,
        "client": browser(who["owner"]),
        "second": browser(who["adviser"]),
        "base": f"/api/v1/o/{org.public_id}/sheets",
        **who,
    }


def call(client: Client, method: str, url: str, data: Any = None, **query: Any) -> Any:
    if method == "get":
        return client.get(url, query)
    return getattr(client, method)(url, data or {}, content_type="application/json")


def made(
    ctx: dict[str, Any], name: str = "Lead schedule — Dec 2026", **body: Any
) -> dict[str, Any]:
    response = call(ctx["client"], "post", ctx["base"], {"name": name, **body})
    assert response.status_code == 201, response.content
    created: dict[str, Any] = response.json()
    return created


def test_create_list_search_filter_update_delete(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    lead = made(ctx, period_start="2026-12-01", period_end="2026-12-31", tags=["Year-end"])
    assert [t["name"] for t in lead["tabs"]] == ["Sheet1"]
    assert (lead["read_only"], lead["template_origin"], lead["updated_by"]) == (
        False,
        "",
        "Dana Lee",
    )
    made(ctx, "Bank lead — RBC", period_start="2026-11-01", period_end="2026-11-30", tags=["Bank"])
    made(ctx, "Notes")
    listed = call(c, "get", base).json()
    assert listed["count"] == 3 and listed["tags"] == ["Bank", "Year-end"]
    assert listed["results"][0]["tab_count"] == 1

    def names(**q: str) -> list[str]:
        return [w["name"] for w in call(c, "get", base, **q).json()["results"]]

    assert names(q="lead") == ["Bank lead — RBC", "Lead schedule — Dec 2026"]
    assert names(period="2026-12") == ["Lead schedule — Dec 2026"]
    assert names(tag="year-end") == ["Lead schedule — Dec 2026"]
    assert len(names(template="blank")) == 3 and names(template="Lead schedule template") == []
    assert call(c, "get", base, period="Dec").status_code == 400
    url = f"{base}/{lead['id']}"
    updated = call(c, "patch", url, {"name": "Lead schedule — Dec 2026 (final)", "tags": ["Final"]})
    assert updated.status_code == 200 and updated.json()["tags"] == ["Final"]
    taken = call(c, "patch", url, {"name": "notes"})
    assert taken.status_code == 400 and "name" in taken.json()
    assert call(c, "delete", url).status_code == 204
    assert call(c, "get", url).status_code == 404
    assert call(c, "get", base).json()["count"] == 2


def test_tabs_rename_follows_formulas_move_freeze_delete(ctx: dict[str, Any]) -> None:
    c = ctx["client"]
    book = made(ctx)
    url = f"{ctx['base']}/{book['id']}"
    lead = book["tabs"][0]
    rates = call(c, "post", f"{url}/tabs", {"name": "Rates"}).json()
    assert call(c, "post", f"{url}/tabs", {"name": "rates"}).status_code == 400
    call(
        c,
        "post",
        f"{url}/tabs/{rates['id']}/patch",
        {"base_version": 0, "changes": [{"cell": "A1", "set": 0.13}]},
    )
    saved = call(
        c,
        "post",
        f"{url}/tabs/{lead['id']}/patch",
        {"base_version": 0, "changes": [{"cell": "A1", "set": {"f": "=100*Rates!A1"}}]},
    ).json()
    assert saved["values"] == {"A1": 13}
    renamed = call(c, "patch", f"{url}/tabs/{rates['id']}", {"name": "Tax rates"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Tax rates"
    tab = call(c, "get", f"{url}/tabs/{lead['id']}").json()
    assert tab["cells"]["A1"] == {"f": "=100*'Tax rates'!A1", "v": 13}
    assert tab["version"] == 2 and tab["values"] == {"A1": 13}
    frozen = call(
        c,
        "patch",
        f"{url}/tabs/{lead['id']}",
        {"frozen_rows": 1, "frozen_cols": 1, "col_widths": {"A": 180}},
    ).json()
    assert (frozen["frozen_rows"], frozen["frozen_cols"], frozen["col_widths"]) == (
        1,
        1,
        {"A": 180},
    )
    moved = call(c, "patch", f"{url}/tabs/{rates['id']}", {"position": 0}).json()
    assert moved["position"] == 0
    assert [t["name"] for t in call(c, "get", url).json()["tabs"]] == ["Tax rates", "Sheet1"]
    assert call(c, "delete", f"{url}/tabs/{rates['id']}").status_code == 204
    assert call(c, "get", f"{url}/tabs/{lead['id']}").json()["values"] == {"A1": {"error": "#REF!"}}
    last = call(c, "delete", f"{url}/tabs/{lead['id']}")
    assert last.status_code == 409 and last.json()["code"] == "sheets.sheet.last"


def test_two_users_patch_different_cells_and_the_same_cell(ctx: dict[str, Any]) -> None:
    book = made(ctx)
    url = f"{ctx['base']}/{book['id']}/tabs/{book['tabs'][0]['id']}"
    ana, sam = ctx["client"], ctx["second"]
    first = call(
        ana, "post", f"{url}/patch", {"base_version": 0, "changes": [{"cell": "A1", "set": 1}]}
    )
    second = call(
        sam, "post", f"{url}/patch", {"base_version": 0, "changes": [{"cell": "B1", "set": 2}]}
    )
    assert (first.json()["version"], second.json()["version"]) == (1, 2)
    assert second.json()["remote"] == {"A1": 1}
    clash = call(
        sam,
        "post",
        f"{url}/patch",
        {"base_version": 0, "changes": [{"cell": "A1", "set": 9}, {"cell": "C1", "set": 3}]},
    ).json()
    assert clash["applied"] == ["C1"]
    assert clash["conflicts"][0]["cell"] == "A1" and clash["conflicts"][0]["by"] == "Dana Lee"
    tab = call(ana, "get", url).json()
    assert tab["cells"] == {"A1": 1, "B1": 2, "C1": 3}
    since = call(ana, "get", f"{url}/changes", since=1).json()
    assert since["version"] == 3 and since["cells"] == {"B1": 2, "C1": 3}
    bad = call(
        ana, "post", f"{url}/patch", {"base_version": 3, "changes": [{"cell": "A0", "set": 1}]}
    )
    assert bad.status_code == 400 and bad.json()["problems"][0]["code"] == "sheets.cell.address"
    stale = call(ana, "post", f"{url}/patch", {"base_version": 99, "changes": []})
    assert stale.status_code == 409 and stale.json()["code"] == "sheets.patch.version"
    assert call(ana, "get", f"{url}/changes", since="x").status_code == 400


def test_people_without_the_permission(ctx: dict[str, Any]) -> None:
    book = made(ctx)
    clerk = User.objects.create_user("clerk@maple.ca", name="Pat Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="sales")
    client = browser(clerk)
    assert client.get(ctx["base"]).status_code == 403
    assert call(client, "post", ctx["base"], {"name": "X"}).status_code == 403
    url = f"{ctx['base']}/{book['id']}/tabs/{book['tabs'][0]['id']}/patch"
    assert call(client, "post", url, {"base_version": 0, "changes": []}).status_code == 403


def test_another_organisations_sheet_is_a_404(ctx: dict[str, Any]) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    theirs = workbook(other, "Theirs")
    url = f"{ctx['base']}/{theirs.public_id}"
    tab = theirs.sheets.model._base_manager.filter(workbook=theirs).first()
    assert tab is not None
    for path in (
        url,
        f"{url}/tabs",
        f"{url}/tabs/{tab.public_id}",
        f"{url}/tabs/{tab.public_id}/changes",
    ):
        assert ctx["client"].get(path).status_code == 404


def test_without_accounting_the_402_names_accounting(ctx: dict[str, Any]) -> None:
    api = APIClient()
    api.force_authenticate(ctx["owner"])
    package("starter", ["accounting"], "Starter")
    subscribe(ctx["org"], package("tax_only", ["tax"], "Tax only"))
    response = api.get(ctx["base"])
    assert response.status_code == 402 and response.data["product"] == "accounting"


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "",
        "/{public_id}",
        "/{public_id}/tabs",
        "/{workbook_public_id}/tabs/{public_id}",
        "/{workbook_public_id}/tabs/{public_id}/patch",
        "/{workbook_public_id}/tabs/{public_id}/changes",
    ):
        assert f"/api/v1/o/{{org}}/sheets{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.sheets_sweep_urls")
    # L-02: refresh, ledger-status; L-03: templates, instantiate, versions, restore, signoff;
    # L-04: import, export
    assert len(results) == 15
    assert [r.problems for r in results if not r.ok] == []


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("=Rates!A1*2", "='Tax rates'!A1*2"),
        ("=SUM(rates!A1:B2)+'Rates'!C3", "=SUM('Tax rates'!A1:B2)+'Tax rates'!C3"),
        ('="Rates!A1"&Rates!A1', "=\"Rates!A1\"&'Tax rates'!A1"),
        ("=OtherRates!A1+Rates2!A1", "=OtherRates!A1+Rates2!A1"),
    ],
)
def test_rename_references(formula: str, expected: str) -> None:
    assert rename_references(formula, "Rates", "Tax rates") == expected
