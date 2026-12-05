"""H-13-T08 — APIs /api/v1/o/<org>/analytics/kpis (grid), /analytics/kpis/{key}/detail, export
(XLSX / PDF), thresholds.

Acceptance: OpenAPI paths; tenant sweep clean; 402 without the group's product (Inventory). Also:
the grid body (group, sections, period, compare, values = the evaluation service, explainer,
trend, can_manage), parameter refusals naming the field, the detail with its 12-period trend and
compare inputs, readable exports, thresholds set / refused / removed and audited, 404 for an
unknown KPI."""

from __future__ import annotations

import io
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.tenancy.context import org_context
from numo9.tenancy.sweep import run_sweep
from tests.kpi_helpers import kpi_books, map_cost

pytestmark = pytest.mark.django_db
OCTOBER = {"from": "2026-10-01", "to": "2026-10-31"}


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = kpi_books()
    map_cost(books, "fixed", account="premises")
    map_cost(books, "fixed", subtype="amortisation")
    map_cost(books, "variable", account="freight")
    client = Client()
    client.force_login(books["owner"])
    return {**books, "client": client, "base": f"/api/v1/o/{books['org'].public_id}/analytics/kpis"}


def get(ctx: dict[str, Any], url: str = "", **params: Any) -> Any:
    return ctx["client"].get(f"{ctx['base']}{url}", {**OCTOBER, **params})


def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.content
    return response.json()


def test_grid_body(ctx: dict[str, Any]) -> None:
    body = ok(get(ctx, trend="3"))
    assert body["group"]["code"] == "inventory"
    assert [s["code"] for s in body["group"]["sections"]] == ["profitability", "efficiency", "risk"]
    assert body["period"] == {**OCTOBER, "preset": "custom"}
    assert body["compare"] == {"from": "2026-09-01", "to": "2026-09-30", "mode": "previous"}
    assert body["can_manage"] is True
    kpis = {k["key"].rsplit(".", 1)[1]: k for k in body["kpis"]}
    assert len(kpis) == 9
    margin = kpis["gross_margin_pct"]
    assert (margin["name"], margin["unit"], margin["decimals"]) == ("Gross margin", "percent", 1)
    assert (margin["value"], margin["section"], margin["default_formula"]) == (
        "91.5",
        "profitability",
        True,
    )
    assert margin["formula"]["expression"] == "(R - C) / R * 100"
    assert [i["source"] for i in margin["inputs"]] == ["revenue", "cogs"]
    assert [t["value"] for t in margin["trend"]] == [None, None, "91.5"]
    assert kpis["stockout_rate_pct"]["change"] == "12.8"
    assert kpis["break_even_units"]["value"] == "6"


def test_parameters_are_refused_by_field(ctx: dict[str, Any]) -> None:
    for params, field in (
        ({"preset": "forever", "from": "", "to": ""}, "preset"),
        ({"to": "2099-01-01"}, "to"),
        ({"to": "2026-09-01"}, "to"),
        ({"compare": "yesterday"}, "compare"),
        ({"trend": "13"}, "trend"),
        ({"group": "payroll"}, "group"),
    ):
        response = get(ctx, **params)
        assert response.status_code == 400, params
        assert (response.json()["code"], response.json()["field"]) == ("kpis.parameter", field)
    assert (
        ok(get(ctx, preset="last_month", **{"from": "", "to": ""}))["period"]["preset"]
        == "last_month"
    )


def test_detail_and_unknown_kpi(ctx: dict[str, Any]) -> None:
    body = ok(get(ctx, "/kpi.inventory.gross_margin_pct/detail"))
    [kpi] = body["kpis"]
    assert len(kpi["trend"]) == 12 and kpi["trend"][-1] == {**OCTOBER, "value": "91.5"}
    assert [(i["name"], i["value"]) for i in kpi["compare_inputs"]] == [
        ("R", "0.00"),
        ("C", "0.00"),
    ]
    unknown = get(ctx, "/kpi.inventory.nope/detail")
    assert unknown.status_code == 400 and unknown.json()["field"] == "key"


def test_exports(ctx: dict[str, Any]) -> None:
    from openpyxl import load_workbook

    response = get(ctx, "/export", type="xlsx")
    assert response.status_code == 200
    assert "kpis-inventory-2026-10-01-2026-10-31.xlsx" in response["Content-Disposition"]
    book = load_workbook(io.BytesIO(response.content))
    rows = list(book["KPIs"].iter_rows(values_only=True))
    assert len(rows) == 10 and rows[1][1] == "Gross margin" and rows[1][2] == 91.5
    assert book["Inputs"].max_row > 9
    pdf = get(ctx, "/export", type="pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    detail = get(ctx, "/kpi.inventory.dio/export")
    assert detail.status_code == 200
    assert load_workbook(io.BytesIO(detail.content))["Trend"].max_row == 13
    assert get(ctx, "/export", type="csv").status_code == 400


def test_thresholds(ctx: dict[str, Any]) -> None:
    url = f"{ctx['base']}/kpi.inventory.dio/threshold"

    def put(body: dict[str, str]) -> Any:
        return ctx["client"].put(url, body, content_type="application/json")

    bad = put({"target": "30", "alert": "20"})  # lower is better: alert must be above target
    assert bad.status_code == 400 and bad.json()["field"] == "alert"
    assert put({"target": "x", "alert": "20"}).json()["field"] == "target"
    assert ok(put({"target": "14", "alert": "20"}))["target"] == "14.0"
    dio = next(k for k in ok(get(ctx))["kpis"] if k["key"] == "kpi.inventory.dio")
    assert (dio["status"], dio["status_label"]) == ("watch", "Watch")  # 15.2 days
    assert dio["threshold"] == {"id": dio["threshold"]["id"], "target": "14.0", "alert": "20.0"}
    assert ctx["client"].delete(url).status_code == 204
    dio = next(k for k in ok(get(ctx))["kpis"] if k["key"] == "kpi.inventory.dio")
    assert dio["threshold"] is None and dio["status"] is None
    with org_context(ctx["org"]):
        actions = set(AuditEvent.objects.filter(action__startswith="kpis.kpithreshold.")
                      .values_list("action", flat=True))  # fmt: skip
    assert actions == {"kpis.kpithreshold.created", "kpis.kpithreshold.deleted"}


def test_without_inventory_the_402_names_inventory(ctx: dict[str, Any]) -> None:
    from rest_framework.test import APIClient

    from tests.entitlement_helpers import package, subscribe

    api = APIClient()
    api.force_authenticate(ctx["owner"])
    subscribe(ctx["org"], package("accounting_only", ["accounting"], "Accounting only"))
    for url in ("", "/export", "/kpi.inventory.dio/detail", "/kpi.inventory.dio/export"):
        response = api.get(f"{ctx['base']}{url}", OCTOBER)
        assert response.status_code == 402, url
        assert response.data["product"] == "inventory"
    response = api.put(f"{ctx['base']}/kpi.inventory.dio/threshold", {"target": 1, "alert": 2})
    assert response.status_code == 402
    assert api.get(f"{ctx['base']}/cost-accounts").status_code == 200  # a shared setting


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in ("", "/export", "/{key}/detail", "/{key}/export", "/{key}/threshold",
                  "/cost-accounts"):  # fmt: skip
        assert f"/api/v1/o/{{org}}/analytics/kpis{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.kpis_sweep_urls")
    assert len(results) == 6
    assert [r.problems for r in results if not r.ok] == []


def test_a_kpi_of_another_organisation_is_404_for_every_verb(ctx: dict[str, Any]) -> None:
    from numo9.accounts.models import User
    from numo9.tenancy.models import Organisation, OrganisationMember

    other = Organisation.objects.create(name="Other Co.")
    stranger = User.objects.create_user("lee@other.ca", name="Lee")
    OrganisationMember.objects.create(organisation=other, user=stranger, role="owner")
    client = Client()
    client.force_login(stranger)
    supported = {"/detail": ("get",), "/export": ("get",), "/threshold": ("put", "delete")}
    for url, verbs in supported.items():
        for verb in ("get", "put", "delete", "post"):
            response = getattr(client, verb)(f"{ctx['base']}/kpi.inventory.dio{url}")
            expected = (404,) if verb in verbs else (404, 405)
            assert response.status_code in expected, (url, verb, response.status_code)
