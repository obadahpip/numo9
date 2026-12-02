"""I-01-T14 — fixed-asset API: /api/v1/o/<org>/assets, /asset-types, /cca-classes; permission
assets.manage (assets.view to read); feature keys accounting.fixed_assets.* (the plan's
assets.register). Acceptance: a gated organisation gets 402 naming the product; a cross-org id
is 404 (tenant sweep over every route)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.assets.models import AssetStatus, FixedAsset
from numo9.tenancy.context import org_context
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe

from .asset_helpers import account, asset_books, org_with_chart, posted_asset_bill
from .purchase_helpers import member

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    books: dict[str, Any] = asset_books()
    org = books["org"]
    client = APIClient()
    client.force_authenticate(books["owner"])
    base = f"/api/v1/o/{org.public_id}"
    books.update(api=client, base=base, assets=f"{base}/assets")
    return books


def create(ctx: dict[str, Any], **body: Any) -> Any:
    payload = {
        "name": "Reception desk",
        "asset_type": str(ctx["furniture"].public_id),
        "cost": "10000.00",
        "purchase_date": "2026-07-01",
        **body,
    }
    return ctx["api"].post(ctx["assets"], payload, format="json")


def test_create_with_type_defaults_list_tabs_and_search(ctx: dict[str, Any]) -> None:
    made = create(ctx)
    assert made.status_code == 201, made.data
    body = made.data
    assert body["number"] == "FA-0001" and body["status"] == "draft"
    assert body["in_service_date"] == dt.date(2026, 7, 1)
    assert (body["book_method"], body["useful_life_months"]) == ("sl", 120)
    assert body["cca_class"]["class_no"] == "8" and body["cca_class"]["rate"] == "20.00"
    assert body["accounts"]["cost"]["code"] == "1620"
    assert body["can_register"] and body["can_delete"]
    registered = create(ctx, name="Server rack", cca_class_no="8", register=True)
    assert registered.status_code == 201 and registered.data["status"] == "registered"
    listed = ctx["api"].get(ctx["assets"], {"status": "draft"}).data
    assert [r["name"] for r in listed["results"]] == ["Reception desk"]
    assert listed["status_counts"] == {"draft": 1, "registered": 1, "disposed": 0}
    assert listed["count"] == listed["status_counts"]["draft"]  # a tab's count = its list
    found = ctx["api"].get(ctx["assets"], {"q": "rack"}).data
    assert [r["number"] for r in found["results"]] == ["FA-0002"]
    assert found["status_counts"]["draft"] == 0 and found["total_cost"] == "10000.00"
    bad = ctx["api"].get(ctx["assets"], {"ordering": "serial"})
    assert bad.status_code == 400


def test_named_field_errors_and_state_conflicts(ctx: dict[str, Any]) -> None:
    refused = create(ctx, cost="0", cca_class_no="", register=True)
    assert refused.status_code == 400
    assert {"cost", "cca_class"} <= set(refused.data)
    assert refused.data["cost"][0].code == "assets.asset.cost_required"
    assert FixedAsset._base_manager.filter(organisation=ctx["org"]).count() == 0
    expired = create(ctx, cca_class_no="53")  # Class 53 ended on 31 Dec 2025
    assert expired.status_code == 400 and "cca_class_no" in expired.data
    asset = create(ctx, register=True).data
    url = f"{ctx['assets']}/{asset['id']}"
    edited = ctx["api"].patch(url, {"cost": "9500.00"}, format="json")
    assert edited.status_code == 200 and edited.data["cost"] == "9500.00"
    zero = ctx["api"].patch(url, {"cost": "0"}, format="json")
    assert zero.status_code == 400 and "cost" in zero.data
    gone = ctx["api"].delete(url)
    assert gone.status_code == 409 and gone.data["code"] == "assets.asset.not_deletable"
    again = ctx["api"].post(f"{url}/register", {}, format="json")
    assert again.status_code == 409 and again.data["code"] == "assets.asset.not_draft"
    draft = create(ctx, name="Spare chair").data
    assert ctx["api"].delete(f"{ctx['assets']}/{draft['id']}").status_code == 204
    assert ctx["api"].get(f"{ctx['assets']}/{draft['id']}").status_code == 404


def test_register_from_bill_and_bill_links(ctx: dict[str, Any]) -> None:
    bill = posted_asset_bill(ctx, [("1", "3000.00")], tax="purchase.ON.standard")
    with org_context(ctx["org"]):
        line = bill.lines.get()
    links = ctx["api"].get(f"{ctx['assets']}/bill-links", {"bill": str(bill.public_id)}).data
    assert links["posted"] is True
    [row] = links["lines"]
    assert row["asset_account"] is True and row["remaining"] == "3000.00"
    asset = create(ctx, cost="3000.00", purchase_date="2026-06-15").data
    done = ctx["api"].post(
        f"{ctx['assets']}/{asset['id']}/register", {"bill_line": str(line.public_id)}, format="json"
    )
    assert done.status_code == 200, done.data
    assert done.data["status"] == "registered"
    assert done.data["source"]["kind"] == "bill" and done.data["source"]["bill"] == str(
        bill.public_id
    )
    links = ctx["api"].get(f"{ctx['assets']}/bill-links", {"bill": str(bill.public_id)}).data
    assert links["lines"][0]["remaining"] == "0.00"
    assert [a["number"] for a in links["lines"][0]["assets"]] == [asset["number"]]


def test_from_bill_line_split(ctx: dict[str, Any]) -> None:
    bill = posted_asset_bill(ctx, [("1", "5000.00")], number="SPLIT")
    with org_context(ctx["org"]):
        line = bill.lines.get()
    url = f"{ctx['assets']}/from-bill-line"
    short = ctx["api"].post(
        url,
        {
            "bill_line": str(line.public_id),
            "splits": [{"name": "Desk", "cost": "3000.00"}, {"name": "Chair", "cost": "1000.00"}],
        },
        format="json",
    )
    assert short.status_code == 400 and short.data["splits"][0].code == "assets.asset.split_total"
    made = ctx["api"].post(url, {"bill_line": str(line.public_id), "count": 2}, format="json")
    assert made.status_code == 201
    assert [r["cost"] for r in made.data["results"]] == ["2500.00", "2500.00"]


def test_schedule_preview_overview_and_reconciliation(ctx: dict[str, Any]) -> None:
    preview = ctx["api"].post(
        f"{ctx['assets']}/schedule-preview",
        {
            "asset_type": str(ctx["furniture"].public_id),
            "cost": "10000.00",
            "in_service_date": "2026-07-01",
            "cca_class_no": "8",
        },
        format="json",
    )
    assert preview.status_code == 200
    rows = preview.data["rows"]
    assert len(rows) == 5
    assert [r["cca"] for r in rows[:2]] == ["1000.00", "1800.00"]
    incomplete = ctx["api"].post(
        f"{ctx['assets']}/schedule-preview",
        {"asset_type": str(ctx["furniture"].public_id), "cost": "500.00"},
        format="json",
    )
    assert incomplete.data["rows"] == [] and "tax" in incomplete.data["problems"]
    overview = ctx["api"].get(f"{ctx['assets']}/overview").data
    assert overview["setup_required"] is False and overview["empty"] is True
    assert overview["start_source"] == "fiscal_year" and overview["asset_types"] == 6
    saved = create(ctx, cca_class_no="8").data
    schedule = ctx["api"].get(f"{ctx['assets']}/{saved['id']}/schedule").data
    assert schedule["rows"][0]["cca"] == "1000.00"
    based = (
        ctx["api"]
        .post(
            f"{ctx['assets']}/schedule-preview",
            {"id": saved["id"], "cost": "20000.00"},
            format="json",
        )
        .data
    )
    assert based["rows"][0]["cca"] == "2000.00"
    recon = ctx["api"].get(f"{ctx['assets']}/reconciliation", {"as_of": "2026-12-31"}).data
    assert recon["difference"] == "0.00" and recon["balanced"] is True
    assert ctx["api"].get(f"{ctx['assets']}/reconciliation", {"as_of": "x"}).status_code == 400


def test_from_document(ctx: dict[str, Any]) -> None:
    from numo9.files import storage
    from numo9.files.models import Document

    with org_context(ctx["org"]):
        document = Document(
            organisation=ctx["org"],
            name="forklift.pdf",
            file_key=storage.new_key(ctx["org"], "forklift.pdf"),
            mime="application/pdf",
            size=10,
            status="clean",
        )
        document.save()
    made = ctx["api"].post(
        f"{ctx['assets']}/from-document",
        {"document": str(document.public_id), "cost": "18000.00", "cca_class_no": "8"},
        format="json",
    )
    assert made.status_code == 201, made.data
    assert made.data["name"] == "Forklift" and made.data["cost"] == "18000.00"
    assert made.data["cca_class"]["class_no"] == "8"


def test_asset_types_and_cca_classes(ctx: dict[str, Any]) -> None:
    types_url = f"{ctx['base']}/asset-types"
    listed = ctx["api"].get(types_url).data["results"]
    assert len(listed) == 6 and all(t["assets"] == 0 for t in listed)
    wrong = ctx["api"].post(
        types_url,
        {
            "name": "Tools",
            "cost_account": str(account(ctx["org"], "6500").public_id),
            "accum_dep_account": str(account(ctx["org"], "1651").public_id),
            "dep_expense_account": str(account(ctx["org"], "6500").public_id),
            "default_useful_life_months": 60,
        },
        format="json",
    )
    assert wrong.status_code == 400
    assert wrong.data["cost_account"][0].code == "assets.asset_type.cost_account_type"
    made = ctx["api"].post(
        types_url,
        {
            "name": "Tools",
            "cost_account": str(account(ctx["org"], "1650").public_id),
            "accum_dep_account": str(account(ctx["org"], "1651").public_id),
            "dep_expense_account": str(account(ctx["org"], "6500").public_id),
            "default_book_method": "db",
            "default_book_rate": "30.00",
            "default_cca_class_no": "8",
        },
        format="json",
    )
    assert made.status_code == 201, made.data
    tool_url = f"{types_url}/{made.data['id']}"
    assert ctx["api"].patch(tool_url, {"name": "Hand tools"}, format="json").data["name"] == (
        "Hand tools"
    )
    furniture_url = f"{types_url}/{ctx['furniture'].public_id}"
    create(ctx)
    in_use = ctx["api"].delete(furniture_url)
    assert in_use.status_code == 409 and in_use.data["code"] == "assets.asset_type.in_use"
    assert ctx["api"].delete(tool_url).status_code == 204
    classes = f"{ctx['base']}/cca-classes"
    in_2026 = [c["class_no"] for c in ctx["api"].get(classes, {"on": "2026-07-01"}).data["results"]]
    assert "8" in in_2026 and "53" not in in_2026  # expired class not offered
    in_2025 = [c["class_no"] for c in ctx["api"].get(classes, {"on": "2025-07-01"}).data["results"]]
    assert "53" in in_2025
    eight = ctx["api"].get(classes, {"q": "8"}).data["results"]
    assert eight[0]["label"].startswith("Class 8 — ")
    every = ctx["api"].get(classes, {"all": "true"}).data["results"]
    assert len(every) > len(in_2026)


def test_people_without_the_permission_get_403(ctx: dict[str, Any]) -> None:
    employee = member(ctx["org"], "staff@refined.ca", "employee")
    client = APIClient()
    client.force_authenticate(employee)
    assert client.get(ctx["assets"]).status_code == 403
    refused = client.post(ctx["assets"], {"name": "x"}, format="json")
    assert refused.status_code == 403
    delegate = member(ctx["org"], "cpa@refined.ca", "accountant_delegate")
    client.force_authenticate(delegate)
    assert client.get(ctx["assets"]).status_code == 200
    assert create({**ctx, "api": client}).status_code == 201


def test_without_accounting_the_402_names_accounting(ctx: dict[str, Any]) -> None:
    package("starter", ["accounting"], "Starter")
    subscribe(ctx["org"], package("tax_only", ["tax"], "Tax only"))
    for response in (
        ctx["api"].get(ctx["assets"]),
        ctx["api"].get(f"{ctx['base']}/cca-classes"),
        ctx["api"].get(f"{ctx['assets']}/overview"),
        create(ctx),
    ):
        assert response.status_code == 402
        assert response.data["product"] == "accounting"


def test_accounting_package_uses_the_register(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("starter", ["accounting"], "Starter"))
    assert ctx["api"].get(ctx["assets"]).status_code == 200


def test_cross_organisation_ids_are_404(ctx: dict[str, Any]) -> None:
    other = org_with_chart("Another Org Ltd.")
    client = APIClient()
    client.force_authenticate(member(other, "owner@another.ca", "owner"))
    mine = create(ctx).data
    theirs = f"/api/v1/o/{other.public_id}/assets/{mine['id']}"
    assert client.get(theirs).status_code == 404
    assert client.patch(theirs, {"name": "x"}, format="json").status_code == 404
    assert client.get(f"{ctx['assets']}/{mine['id']}").status_code == 404
    assert FixedAsset._base_manager.get(public_id=mine["id"]).status == AssetStatus.DRAFT


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["api"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "assets",
        "assets/overview",
        "assets/reconciliation",
        "assets/schedule-preview",
        "assets/from-bill-line",
        "assets/from-document",
        "assets/bill-links",
        "assets/import",
        "assets/{public_id}",
        "assets/{public_id}/register",
        "assets/{public_id}/schedule",
        "asset-types",
        "asset-types/{public_id}",
        "cca-classes",
    ):
        assert f"/api/v1/o/{{org}}/{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.assets_sweep_urls")
    assert len(results) == 14  # + assets/import (I-01-T20)
    assert [r.problems for r in results if not r.ok] == []
