"""G-07-T08 — /api/v1/o/<org>/tax/gifi/: mappings (list, bulk map), codes, suggest, export
preview, CSV and GIFI flat-file downloads (409 while blocked), Schedule 141; feature tax.gifi
(402 naming Tax without it); permissions tax.gifi.view / tax.gifi.map; tenant sweep.
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.tax.gifi_writers import validate_gfi
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe

from .asset_helpers import account
from .gifi_helpers import new_account, post, t2_year
from .period_close_helpers import close_books
from .purchase_helpers import member

pytestmark = pytest.mark.django_db

Q = {"year_end": "2026-12-31"}


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = close_books()
    t2_year(books["org"])
    client = APIClient()
    client.force_authenticate(books["owner"])
    return {**books, "api": client, "base": f"/api/v1/o/{books['org'].public_id}/tax/gifi"}


def test_mappings_list_and_bulk_map(ctx: dict[str, Any]) -> None:
    api, base, org = ctx["api"], ctx["base"], ctx["org"]
    body = api.get(f"{base}/mappings", {"date": "2026-12-31"}).data
    assert body["unmapped_count"] == 0 and body["blocker_count"] == 0
    meals = next(row for row in body["accounts"] if row["code"] == "6010")
    assert meals["gifi"] == {"code": "8523", "description": "Meals and entertainment"}
    assert (meals["source"], meals["amount"], meals["blocks_export"]) == (
        "account",
        "1200.25",
        False,
    )

    sundry = new_account(org, "6995", "Meals – team lunches", "operating_expense")
    other = new_account(org, "6996", "Sundry", "operating_expense")
    post(org, [(sundry, "40.00", "0"), ("1010", "0", "40.00")])
    body = api.get(f"{base}/mappings", {"date": "2026-12-31", "unmapped": "1"}).data
    assert body["unmapped_count"] == 2 and body["blocker_count"] == 1
    rows = {row["code"]: row for row in body["accounts"]}
    assert set(rows) == {"6995", "6996"}
    assert rows["6995"]["suggestion"]["code"] == "8523" and rows["6995"]["blocks_export"]

    response = api.post(
        f"{base}/mappings",
        {
            "effective_from": None,
            "items": [
                {"account": str(sundry.public_id), "gifi": "8523"},
                {"account": str(other.public_id), "gifi": "1000"},  # range refused
                {"account": str(account(org, "4000").public_id), "gifi": "2599"},  # total
            ],
        },
        format="json",
    )
    assert response.status_code == 200, response.data
    results = response.data["results"]
    assert [r["ok"] for r in results] == [True, False, False]
    assert results[1]["error"]["code"] == "tax.gifi.range"
    assert results[2]["error"]["code"] == "tax.gifi.total"
    assert response.data["unmapped_count"] == 1

    dated = api.post(
        f"{base}/mappings",
        {
            "effective_from": "2026-07-01",
            "items": [{"account": str(other.public_id), "gifi": "9270"}],
        },
        format="json",
    )
    assert dated.data["results"][0]["effective_from"].isoformat() == "2026-07-01"
    row = next(
        r
        for r in api.get(f"{base}/mappings", Q | {"date": "2026-12-31"}).data["accounts"]
        if r["code"] == "6996"
    )
    assert (row["source"], row["effective_from"].isoformat()) == ("mapping", "2026-07-01")
    bad = api.post(f"{base}/mappings", {"items": []}, format="json")
    assert bad.status_code == 400


def test_codes_tree_and_suggest(ctx: dict[str, Any]) -> None:
    api, base = ctx["api"], ctx["base"]
    sections = api.get(f"{base}/codes", {"type": "expense", "q": "meals"}).data["sections"]
    assert sections == [
        {
            "schedule": 125,
            "section": "operating_expenses",
            "label": "Operating expenses",
            "codes": [{"code": "8523", "description": "Meals and entertainment"}],
        }
    ]
    every = api.get(f"{base}/codes").data["sections"]
    assert {s["schedule"] for s in every} == {100, 125}
    assert not any(c["code"] == "2599" for s in every for c in s["codes"])
    found = api.get(f"{base}/suggest", {"name": "Meals", "subtype": "operating_expense"}).data
    assert found["suggestions"][0] == {
        "code": "8523",
        "description": "Meals and entertainment",
        "rule": "keyword",
    }
    assert api.get(f"{base}/suggest", {"name": "x", "subtype": "nope"}).status_code == 400
    assert api.get(f"{base}/codes", {"type": "nope"}).status_code == 400


def test_export_preview_and_files(ctx: dict[str, Any]) -> None:
    api, base = ctx["api"], ctx["base"]
    body = api.get(f"{base}/export", Q).data
    assert body["ready"] and body["blockers"] == []
    assert body["year"]["start"].isoformat() == "2026-01-01"
    lines100 = {line["code"]: line for line in body["schedules"]["100"]}
    assert lines100["2599"]["amount"] == lines100["3640"]["amount"] == "128300.25"
    assert lines100["1002"]["accounts"][0]["code"] == "1010"
    assert all(row["difference"] == "0.00" for row in body["tie_out"])
    assert body["tax_trial_balance"]["balanced"] is True
    assert body["schedule_141"]["values"]["engagement_type"] == "compilation"

    csv = api.get(f"{base}/export/csv", Q)
    assert csv.status_code == 200 and csv["Content-Type"].startswith("text/csv")
    assert 'filename="gifi-refined-interiors-inc-20261231.csv"' in csv["Content-Disposition"]
    assert b"2599" in csv.content
    gfi = api.get(f"{base}/export/gfi", Q)
    assert gfi.status_code == 200 and validate_gfi(gfi.content) == []


def test_export_blocked_is_409(ctx: dict[str, Any]) -> None:
    api, base, org = ctx["api"], ctx["base"], ctx["org"]
    sundry = new_account(org, "6995", "Sundry", "operating_expense")
    post(org, [(sundry, "40.00", "0"), ("1010", "0", "40.00")])
    preview = api.get(f"{base}/export", Q).data
    assert preview["ready"] is False
    assert (
        preview["blockers"][0]["code"] == "6995" and preview["blockers"][0]["reason"] == "unmapped"
    )
    for route in ("csv", "gfi"):
        response = api.get(f"{base}/export/{route}", Q)
        assert response.status_code == 409
        assert response.data["code"] == "tax.gifi.blocked"
        assert response.data["blockers"][0]["amount"] == "40.00"
    assert api.get(f"{base}/export", {"year_end": "31/12/2026"}).status_code == 400


def test_schedule_141_get_and_put(ctx: dict[str, Any]) -> None:
    api, base = ctx["api"], ctx["base"]
    body = api.get(f"{base}/schedule-141", Q).data
    assert body["saved"] is False and body["practice"] == "North Star CPA"
    saved = api.put(
        f"{base}/schedule-141?year_end=2026-12-31",
        {"engagement_type": "review", "commitments": True},
        format="json",
    )
    assert saved.status_code == 200, saved.data
    assert saved.data["saved"] and saved.data["values"]["commitments"] is True
    assert len(saved.data["rows"]) == 13
    bad = api.put(
        f"{base}/schedule-141?year_end=2026-12-31", {"engagement_type": "x"}, format="json"
    )
    assert bad.status_code == 400


#: org role → (GET, POST mappings) statuses.
MATRIX = {
    "owner": (200, 200),
    "admin": (200, 200),
    "accountant_delegate": (200, 200),
    "sales": (403, 403),
    "purchasing": (403, 403),
    "employee": (403, 403),
}


def test_permission_matrix(ctx: dict[str, Any]) -> None:
    from numo9.rbac.system_roles import system_role

    org, base = ctx["org"], ctx["base"]
    target = str(account(org, "6010").public_id)
    for role, (view, mapping) in MATRIX.items():
        client = APIClient()
        client.force_authenticate(member(org, f"matrix-{role}@maple.ca", role))
        assert client.get(f"{base}/mappings").status_code == view, role
        assert client.get(f"{base}/export", Q).status_code == view, role
        posted = client.post(
            f"{base}/mappings", {"items": [{"account": target, "gifi": "8523"}]}, format="json"
        )
        assert posted.status_code == mapping, role
    for role, may_map in (("reviewer", False), ("read_only", False), ("accountant", True)):
        keys = system_role("practice", role).permission_keys()
        assert "tax.gifi.view" in keys, role
        assert ("tax.gifi.map" in keys) is may_map, role


def test_without_tax_the_402_names_tax(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("books_only", ["accounting"], "Books only"))
    api, base = ctx["api"], ctx["base"]
    for response in (
        api.get(f"{base}/mappings"),
        api.post(f"{base}/mappings", {"items": []}, format="json"),
        api.get(f"{base}/codes"),
        api.get(f"{base}/export", Q),
        api.get(f"{base}/export/gfi", Q),
        api.put(f"{base}/schedule-141", {}, format="json"),
    ):
        assert response.status_code == 402
        assert response.data["product"] == "tax"


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["api"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "mappings",
        "codes",
        "suggest",
        "export",
        "export/csv",
        "export/gfi",
        "schedule-141",
    ):
        assert f"/api/v1/o/{{org}}/tax/gifi/{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.gifi_sweep_urls")
    assert len(results) == 7
    assert [r.problems for r in results if not r.ok] == []
