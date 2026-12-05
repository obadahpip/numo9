"""H-12-T10 — APIs /api/v1/o/<org>/inventory/analytics/margins and /price-scenarios/ (CRUD,
project, compare, apply), variable cost rules and the pricing settings; feature inventory.pricing.

Acceptance: OpenAPI paths; tenant sweep clean; 402 without the Inventory product. Also: margins
body (rows, totals, waterfall, formula versions), refusals naming the field, a scenario's life
(create → patch lines / set / add / remove → project → compare → preview → apply), discard,
permissions (sales may read, not write; apply needs inventory.pricing.apply), another
organisation's scenario is a 404."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.accounts.models import User
from numo9.inventory.pricing_models import PriceScenario
from numo9.items.models import PriceListItem
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.pricing_helpers import scenario_books

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]
OCT = {"from": "2026-10-01", "to": "2026-10-31"}
TODAY = dt.date(2026, 12, 1)


@pytest.fixture
def ctx(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setattr("numo9.inventory.pricing_apply._today", lambda organisation: TODAY)
    books = scenario_books()
    client = Client()
    client.force_login(books["owner"])
    return {**books, "client": client, "base": f"/api/v1/o/{books['org'].public_id}/inventory"}


def call(ctx: dict[str, Any], method: str, url: str, body: Any = None, client: Any = None) -> Any:
    who = client or ctx["client"]
    target = f"{ctx['base']}/{url}"
    if method == "get":
        return who.get(target, body or {})
    return getattr(who, method)(target, body or {}, content_type="application/json")


def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.content
    return response.json()


def member(ctx: dict[str, Any], email: str, role: str) -> Client:
    user = User.objects.create_user(email, name=role.title())
    OrganisationMember.objects.create(organisation=ctx["org"], user=user, role=role)
    browser = Client()
    browser.force_login(user)
    return browser


@pytest.mark.urls(__name__)
def test_margins_body(ctx: dict[str, Any]) -> None:
    body = ok(call(ctx, "get", "analytics/margins", {**OCT, "group": "sku"}))
    assert body["period"] == {"from": "2026-10-01", "to": "2026-10-31", "preset": "custom"}
    rows = {r["code"]: r for r in body["rows"]}
    assert rows["CH-100"] | {"key": None} == {
        "key": None, "code": "CH-100", "name": ctx["chair"].name, "costed": True, "units": "14",
        "revenue": "1680.00", "cogs": "840.00", "gross_profit": "840.00", "gm_pct": "50.0",
        "variable_costs": "177.20",
        "costs": {"commission": "100.80", "payment_processing": "44.40", "packaging": "32.00"},
        "cm": "662.80", "cm_pct": "39.5", "price_per_unit": "120.00", "gp_per_unit": "60.00",
        "cm_per_unit": "47.34",
    }  # fmt: skip
    assert rows["CH-100"]["key"] == str(ctx["chair"].public_id)
    assert rows["DLV"]["cogs"] is None and rows["DLV"]["costed"] is False  # n/a
    assert body["totals"]["cm"] == "1600.05" and body["totals"]["cm_pct"] == "36.1"
    assert [s["step"] for s in body["waterfall"]][::7] == ["revenue", "contribution_margin"]
    assert body["formulas"]["inventory.contribution_margin"]["is_default"] is True
    by_category = ok(call(ctx, "get", "analytics/margins", OCT))  # default group: category
    assert by_category["group"] == "category"
    assert {r["name"] for r in by_category["rows"]} == {"Chairs", "Dining", "Lighting", ""}
    dining = ok(
        call(ctx, "get", "analytics/margins", {**OCT, "group": "sku",
                                              "category": str(ctx["dining"].public_id)})
    )  # fmt: skip
    assert [r["code"] for r in dining["rows"]] == ["TB-200", "CH-100"]
    for params, field in (
        ({**OCT, "group": "supplier"}, "group"), ({"preset": "forever"}, "preset"),
        ({"from": "2026-10-31", "to": "2026-10-01"}, "to"), ({"from": "31/10"}, "from"),
        ({**OCT, "location": "not-a-uuid"}, "location"),
    ):  # fmt: skip
        refused = call(ctx, "get", "analytics/margins", params)
        assert refused.status_code == 400 and refused.json()["field"] == field, params


@pytest.mark.urls(__name__)
def test_a_scenarios_life(ctx: dict[str, Any]) -> None:
    items = [str(ctx[k].public_id) for k in ("chair", "table")]
    created = ok(
        call(ctx, "post", "price-scenarios", {
            "name": "Winter markdown", "items": items, "baseline_from": "2026-10-01",
            "baseline_to": "2026-10-31", "change_type": "pct", "change_value": "-10",
            "rounding": "99",
        }),
        201,
    )  # fmt: skip
    assert (created["status"], created["estimate"], created["currency"]) == ("draft", True, "CAD")
    assert "not forecasts" in created["disclaimer"]
    lines = {line["item"]["code"]: line for line in created["lines"]}
    assert lines["CH-100"]["projected"]["price"] == "107.99"
    assert lines["CH-100"]["delta_price"] == "-12.01"
    sid = created["id"]
    patched = ok(
        call(ctx, "patch", f"price-scenarios/{sid}", {
            "name": "Winter markdown v2",
            "lines": [{"item": str(ctx["table"].public_id), "change_type": "target_price",
                       "change_value": "850", "elasticity": "-1"}],
            "add_items": [str(ctx["set"].public_id), str(ctx["lamp"].public_id)],
            "remove_items": [str(ctx["lamp"].public_id)],
        }),
    )  # fmt: skip
    lines = {line["item"]["code"]: line for line in patched["lines"]}
    assert set(lines) == {"CH-100", "TB-200", "SET-5"} and patched["name"] == "Winter markdown v2"
    assert lines["TB-200"]["projected"]["price"] == "849.99"  # the line keeps its .99 rounding
    assert lines["SET-5"]["warnings"][0]["code"] == "no_baseline"
    assert "expected units" in lines["SET-5"]["warnings"][0]["message"]
    every = ok(call(ctx, "patch", f"price-scenarios/{sid}", {"set": {"elasticity": "-1.5"}}))
    assert {line["elasticity"] for line in every["lines"]} == {"-1.5"}
    with_units = ok(
        call(ctx, "patch", f"price-scenarios/{sid}",
             {"lines": [{"item": str(ctx["set"].public_id), "expected_units": "5"}]})
    )  # fmt: skip
    assert {line["item"]["code"]: line for line in with_units["lines"]}["SET-5"]["projected"][
        "units"
    ] != "0"
    assert ok(call(ctx, "post", f"price-scenarios/{sid}/project"))["projected_on"]
    listed = ok(call(ctx, "get", "price-scenarios", {"status": "draft"}))
    assert [s["id"] for s in listed["results"]] == [sid]
    # A second scenario to compare; a fourth one is refused.
    other = ok(call(ctx, "post", "price-scenarios", {
        "name": "Rise", "category": str(ctx["dining"].public_id), "change_value": "4",
        "baseline_from": "2026-10-01", "baseline_to": "2026-10-31",
    }), 201)  # fmt: skip
    assert {line["item"]["code"] for line in other["lines"]} == {"CH-100", "TB-200"}
    compared = ok(call(ctx, "get", "price-scenarios/compare", {"ids": f"{sid},{other['id']}"}))
    assert [s["id"] for s in compared["scenarios"]] == [sid, other["id"]]
    assert compared["best"] in (sid, other["id"]) and compared["disclaimer"]
    too_many = call(ctx, "get", "price-scenarios/compare", {"ids": ",".join([sid] * 4)})
    assert too_many.status_code == 400 and too_many.json()["code"] == "inventory.scenario.compare"
    # Preview, then apply from Jan 4.
    apply = {"price_list": str(ctx["retail"].public_id), "effective_from": "2027-01-04"}
    preview = ok(call(ctx, "post", f"price-scenarios/{sid}/apply", {**apply, "preview": True}))
    # The set joined with no change (its price stays 1,800): skipped.
    assert preview["applied"] is False
    assert (preview["counts"]["changed"], preview["counts"]["skipped"]) == (2, 1)
    with org_context(ctx["org"]):
        assert PriceListItem.objects.filter(valid_from__isnull=False).count() == 0
    applied = ok(call(ctx, "post", f"price-scenarios/{sid}/apply", apply))
    assert applied["applied"] is True and applied["counts"]["changed"] == 2
    detail = ok(call(ctx, "get", f"price-scenarios/{sid}"))
    assert detail["status"] == "applied" and detail["applied"]["from"] == "2027-01-04"
    # An applied scenario can't change or be discarded; a draft can be discarded.
    refused = call(ctx, "patch", f"price-scenarios/{sid}", {"name": "x"})
    assert refused.status_code == 400 and refused.json()["code"] == "inventory.scenario.not_draft"
    assert ok(call(ctx, "delete", f"price-scenarios/{other['id']}"))["status"] == "discarded"


@pytest.mark.urls(__name__)
def test_refusals_and_permissions(ctx: dict[str, Any]) -> None:
    refused = call(ctx, "post", "price-scenarios", {"name": "Empty"})
    assert refused.status_code == 400 and refused.json()["field"] == "items"
    refused = call(
        ctx, "post", "price-scenarios", {"name": "X", "items": [str(ctx["org"].public_id)]}
    )
    assert refused.status_code == 400 and refused.json()["field"] == "items"
    sales = member(ctx, "sales@maple.ca", "sales")
    assert call(ctx, "get", "analytics/margins", OCT, client=sales).status_code == 200
    body = {"name": "X", "items": [str(ctx["chair"].public_id)]}
    assert call(ctx, "post", "price-scenarios", body, client=sales).status_code == 403
    created = ok(call(ctx, "post", "price-scenarios", body), 201)
    apply = {"price_list": str(ctx["retail"].public_id), "effective_from": "2027-01-04"}
    assert (
        call(ctx, "post", f"price-scenarios/{created['id']}/apply", apply, client=sales).status_code
        == 403
    )
    past = call(ctx, "post", f"price-scenarios/{created['id']}/apply",
                {**apply, "effective_from": "2026-01-01"})  # fmt: skip
    assert past.status_code == 400 and past.json()["field"] == "effective_from"
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    assert (
        ctx["client"]
        .get(f"/api/v1/o/{other.public_id}/inventory/price-scenarios/{created['id']}")
        .status_code
        == 404
    )


@pytest.mark.urls(__name__)
def test_variable_cost_rules_and_settings(ctx: dict[str, Any]) -> None:
    listed = ok(call(ctx, "get", "pricing/variable-costs"))
    assert len(listed["results"]) == 6
    made = ok(call(ctx, "post", "pricing/variable-costs", {
        "scope": "item", "item": str(ctx["lamp"].public_id), "kind": "packaging",
        "basis": "amount", "value": "1.25", "effective_from": "2026-11-01",
    }), 201)  # fmt: skip
    assert made["item"]["code"] == "LMP-30" and made["value"] == "1.25"
    overlap = call(ctx, "post", "pricing/variable-costs", {
        "scope": "item", "item": str(ctx["lamp"].public_id), "kind": "packaging",
        "basis": "amount", "value": "2", "effective_from": "2026-12-01",
    })  # fmt: skip
    assert overlap.status_code == 400 and overlap.json()["code"] == "inventory.varcost.overlap"
    changed = ok(call(ctx, "patch", f"pricing/variable-costs/{made['id']}", {"value": "1.50"}))
    assert changed["value"] == "1.5"
    assert call(ctx, "delete", f"pricing/variable-costs/{made['id']}").status_code == 204
    assert len(ok(call(ctx, "get", "pricing/variable-costs"))["results"]) == 6
    assert ok(call(ctx, "get", "pricing/settings")) == {"min_margin_pct": "0.00"}
    assert ok(call(ctx, "put", "pricing/settings", {"min_margin_pct": "25"})) == {
        "min_margin_pct": "25.00"
    }
    assert call(ctx, "put", "pricing/settings", {"min_margin_pct": "100"}).status_code == 400


@pytest.mark.urls(__name__)
def test_without_inventory_the_402_names_inventory(ctx: dict[str, Any]) -> None:
    from rest_framework.test import APIClient

    from tests.entitlement_helpers import package, subscribe

    api = APIClient()
    api.force_authenticate(ctx["owner"])
    subscribe(ctx["org"], package("accounting_only", ["accounting"], "Accounting only"))
    for url in (
        "analytics/margins",
        "price-scenarios",
        "pricing/variable-costs",
        "pricing/settings",
    ):
        response = api.get(f"{ctx['base']}/{url}", OCT)
        assert response.status_code == 402, url
        assert response.data["product"] == "inventory"
    response = api.post(f"{ctx['base']}/price-scenarios", {"name": "x"}, format="json")
    assert response.status_code == 402


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    import yaml

    from numo9.tenancy.sweep import run_sweep

    paths = set(yaml.safe_load(ctx["client"].get("/api/schema/").content)["paths"])
    routes = (
        "analytics/margins", "price-scenarios", "price-scenarios/compare",
        "price-scenarios/{public_id}", "price-scenarios/{public_id}/project",
        "price-scenarios/{public_id}/apply", "price-scenarios/{public_id}/apply/{job_id}",
        "pricing/variable-costs",
        "pricing/variable-costs/{public_id}", "pricing/settings",
    )  # fmt: skip
    for route in routes:
        assert f"/api/v1/o/{{org}}/inventory/{route}" in paths, route
    results = run_sweep(urlconf=__name__)
    mine = [r for r in results if "price-scenarios" in r.route or "pricing/" in r.route
            or "analytics/margins" in r.route]  # fmt: skip
    assert len(mine) == len(routes)
    assert [(r.route, r.problems) for r in mine if r.problems] == []
    assert PriceScenario.objects.unscoped(reason="test").count() == 0
