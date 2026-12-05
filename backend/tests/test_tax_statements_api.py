"""K-08-T11 — /api/v1/o/<org>/reports/tax-statements/{is,bs}?tax_year=&view=: contract (body
shape, parameters, errors), feature tax.corporate.read (402 naming Tax), permission
tax.corporate.view, K-01 layouts, OpenAPI, tenant sweep."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.corptax.provision import confirm
from numo9.corptax.statements import TAX_IS, default_layout
from numo9.corptax.versions import compute
from numo9.reports.layouts import save_draft
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe

from .asset_helpers import org_with_chart
from .corptax_helpers import t2_books
from .purchase_helpers import member

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = org_with_chart()
    t2_books(org)
    owner = member(org, "owner@maple.ca", "owner")
    client = APIClient()
    client.force_authenticate(owner)
    base = f"/api/v1/o/{org.public_id}/reports/tax-statements"
    return {"org": org, "api": client, "base": base}


def test_income_statement_contract(ctx: dict[str, Any]) -> None:
    compute(ctx["org"], 2026)
    confirm(ctx["org"], 2026, number=1, attested=True)
    response = ctx["api"].get(f"{ctx['base']}/is", {"tax_year": 2026})
    assert response.status_code == 200, response.data
    body = response.data
    assert body["report"] == TAX_IS and body["params"] == {"tax_year": 2026, "view": "tax"}
    assert [c["key"] for c in body["columns"]] == ["tax"]
    rows = {r["key"]: r for r in body["rows"]}
    assert rows["net_income_for_tax"]["values"] == ["178500.00"]
    assert rows["income_tax"]["values"] == ["20877.16"]
    assert rows["net_income_after_tax"]["values"] == ["157622.84"]
    for key in (
        "header",
        "tax_year",
        "tax_line",
        "stale",
        "explanations",
        "adjustments",
        "schedule1",
        "loss_carry_forward",
        "links",
        "reconciled",
        "alerts",
    ):
        assert key in body, key
    assert body["tax_year"] == {
        "year": 2026,
        "start": "2026-01-01",
        "end": "2026-12-31",
        "days": 365,
        "is_short": False,
    }
    assert body["tax_line"]["status"] == "confirmed" and body["stale"]["stale"] is False
    assert body["header"]["title"] == "Income statement for tax purposes"
    assert body["header"]["book_label"] == "Tax book"
    assert body["links"] == {"computation": "tax/corporate/2026", "cca": "tax/cca/2026"}


def test_side_by_side_and_balance_sheet(ctx: dict[str, Any]) -> None:
    api, base = ctx["api"], ctx["base"]
    side = api.get(f"{base}/is", {"tax_year": "2026", "view": "side_by_side"}).data
    assert [c["key"] for c in side["columns"]] == ["accounting", "adjustments", "tax"]
    assert side["header"]["book_label"] == "Accounting and tax books, side by side"
    for row in side["rows"]:
        if row["kind"] in ("row", "total"):
            a, adj, t = (D(v or "0") for v in row["values"])
            assert a + adj == t, row["key"]
    assert side["reconciled"] is True
    assert side["explanations"]["account:6010"][0]["text"]
    bs = api.get(f"{base}/bs", {"tax_year": "2026"}).data
    assert bs["report"] == "tax_balance_sheet"
    assert bs["header"]["period_label"] == "As at 31 Dec 2026"
    assert "ucc_reconciliation" in bs and "income_tax" in bs
    totals = {r["key"]: r["values"] for r in bs["rows"]}
    assert totals["total:assets"] == totals["total:liabilities_and_equity"]
    assert bs["tax_line"]["status"] == "none"
    codes = [a["code"] for a in bs["alerts"]]
    assert "tax_statements.no_computation" in codes


def test_parameter_errors(ctx: dict[str, Any]) -> None:
    api, base = ctx["api"], ctx["base"]
    for params, code in (
        ({}, "reports.param.required"),
        ({"tax_year": "soon"}, "reports.param.invalid"),
        ({"tax_year": "1066"}, "reports.param.invalid"),
        ({"tax_year": "2026", "view": "accounting"}, "reports.param.choice"),
    ):
        response = api.get(f"{base}/is", params)
        assert response.status_code == 400, params
        assert response.data["code"] == code
    missing = api.get(f"{base}/bs", {"tax_year": 2026, "layout": "not-a-uuid"})
    assert missing.status_code == 404


def test_k01_layout_applies(ctx: dict[str, Any]) -> None:
    config = default_layout(TAX_IS)
    config["rows"] = [
        {"key": "net_income_for_tax", "label": "Taxable profit"},
        {"key": "gross_profit", "hidden": True},
    ]
    layout = save_draft(ctx["org"], TAX_IS, "Short", params={"view": "tax"}, config=config)
    body = (
        ctx["api"]
        .get(f"{ctx['base']}/is", {"tax_year": 2026, "layout": str(layout.public_id)})
        .data
    )
    assert body["rows"][0]["label"] == "Taxable profit"
    assert "gross_profit" not in [r["key"] for r in body["rows"]]
    assert body["layout"]["name"] == "Short"


def test_permission_and_feature(ctx: dict[str, Any]) -> None:
    client = APIClient()
    client.force_authenticate(member(ctx["org"], "staff@maple.ca", "employee"))
    assert client.get(f"{ctx['base']}/is", {"tax_year": 2026}).status_code == 403
    subscribe(ctx["org"], package("books_only", ["accounting"], "Books only"))
    for kind in ("is", "bs"):
        response = ctx["api"].get(f"{ctx['base']}/{kind}", {"tax_year": 2026})
        assert response.status_code == 402 and response.data["product"] == "tax"


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["api"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for kind in ("is", "bs"):
        operation = paths[f"/api/v1/o/{{org}}/reports/tax-statements/{kind}"]["get"]
        names = {p["name"] for p in operation["parameters"]}
        assert {"tax_year", "view", "layout"} <= names


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.corptax_sweep_urls")
    mine = [r for r in results if "tax-statements" in r.route]
    assert len(mine) == 4  # is, bs and their exports
    assert [r.problems for r in results if not r.ok] == []
