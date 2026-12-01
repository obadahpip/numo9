"""H-05-T12 — costing APIs: costing settings (GET, PUT with the fiscal-year guard's message),
landed-cost receipts picker / preview / apply / list / reverse, movement cost explanation
(average arithmetic, FIFO layers, corrections); RBAC (changes need inventory.stock.post),
OpenAPI, tenant sweep."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.accounts.models import User
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.bill_helpers import bill
from tests.costing_helpers import D, move, tied, use_method
from tests.test_inventory_landed_cost import books as landed_books

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]
books = landed_books


@pytest.fixture
def ctx(books: dict[str, Any]) -> dict[str, Any]:
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["inv"] = f"/api/v1/o/{books['org'].public_id}/inventory"
    return books


def call(ctx: dict[str, Any], method: str, url: str, data: Any = None, client: Any = None) -> Any:
    target = f"{ctx['inv']}/{url}"
    if method == "get":
        return (client or ctx["client"]).get(target, data or {})
    return getattr(client or ctx["client"], method)(
        target, data or {}, content_type="application/json"
    )


def ok(response: Any, code: int = 200) -> Any:
    assert response.status_code == code, response.content
    return response.json()


def test_costing_settings_get_and_put(ctx: dict[str, Any]) -> None:
    body = ok(call(ctx, "get", "costing-settings"))
    assert body["current"] == {
        "method": "average",
        "method_label": "Moving average",
        "per_location": False,
        "effective_from": None,
    }
    assert body["scheduled"] == [] and body["history"] == []
    assert len(body["fiscal_year_starts"]) == 2
    refused = call(
        ctx,
        "put",
        "costing-settings",
        {"method": "fifo", "per_location": False, "effective_from": "2027-06-01"},
    )
    assert refused.status_code == 400
    assert refused.json()["code"] == "inventory.costing.fiscal_year_start"
    assert "first day of a fiscal year" in refused.json()["detail"]
    done = ok(
        call(
            ctx,
            "put",
            "costing-settings",
            {"method": "fifo", "per_location": True, "effective_from": "2028-01-01"},
        )
    )
    assert done["scheduled"][0]["method"] == "fifo" and done["scheduled"][0]["per_location"]
    assert done["history"][0]["set_by"] and not done["history"][0]["in_force"]


def test_landed_cost_picker_preview_apply_reverse(ctx: dict[str, Any]) -> None:
    first = move(ctx, "20", "57.95")
    other = move(ctx, "4", "171.00", item=ctx["table"])
    made = approve_bill(bill(ctx, [("1", "100.00")], account=ctx["freight"]), ctx["owner"])
    with org_context(ctx["org"]):
        line = made.lines.get()
    picker = ok(call(ctx, "get", "landed-costs/receipts", {"bill_line": str(line.public_id)}))
    assert {r["id"] for r in picker["results"]} == {str(first.public_id), str(other.public_id)}
    request = {
        "bill_line": str(line.public_id),
        "receipts": [str(first.public_id), str(other.public_id)],
        "basis": "value",
    }
    preview = ok(call(ctx, "post", "landed-costs/preview", request))
    assert [x["amount"] for x in preview["lines"]] == ["62.89", "37.11"]
    assert (preview["amount"], preview["to_inventory"], preview["to_cogs"]) == (
        "100.00",
        "100.00",
        "0.00",
    )
    applied = ok(call(ctx, "post", "landed-costs", request), 201)
    assert applied["status"] == "applied" and applied["journal"]["number"]
    assert call(ctx, "post", "landed-costs", request).json()["code"] == (
        "inventory.landed_cost.already_allocated"
    )
    listed = ok(call(ctx, "get", "landed-costs", {"bill": str(made.public_id)}))
    assert [x["id"] for x in listed["results"]] == [applied["id"]]
    movements = ok(call(ctx, "get", "movements", {"item": str(ctx["chair"].public_id)}))
    revalued = [m for m in movements["results"] if m["type"] == "revaluation"]
    assert revalued[0]["cost_basis"] == "landed_cost"
    assert revalued[0]["adjusts"] == str(first.public_id)
    assert revalued[0]["source"]["url"].endswith(f"purchases/bills/{made.public_id}")
    back = ok(call(ctx, "post", f"landed-costs/{applied['id']}/reverse", {"reason": "Wrong"}))
    assert back["status"] == "reversed" and back["reversal_journal"]
    assert tied(ctx)


def test_cost_explain_average_and_corrections(ctx: dict[str, Any]) -> None:
    move(ctx, "10", "50.00")
    move(ctx, "10", "56.00")
    issue = move(ctx, "-4")
    body = ok(call(ctx, "get", f"movements/{issue.public_id}/cost-explain"))
    assert body["method"] == "average" and body["before"] == {
        "qty": "20",
        "value": "1060.00",
        "average": "53.000000",
    }
    assert (body["qty"], body["unit_cost"], body["total_cost"]) == ("-4", "53.000000", "-212.00")
    assert body["corrections"] == [] and not body["recalculation_pending"]
    move(ctx, "10", "80.00", day=issue.date.replace(day=issue.date.day - 1))  # back-dated
    again = ok(call(ctx, "get", f"movements/{issue.public_id}/cost-explain"))
    assert again["before"]["average"] == "62.000000"
    assert [c["amount"] for c in again["corrections"]] == ["-36.00"]
    assert (again["effective_total"], again["effective_unit_cost"]) == ("-248.00", "62.000000")
    fix = again["corrections"][0]
    via_fix = ok(call(ctx, "get", f"movements/{fix['id']}/cost-explain"))
    assert via_fix["correction_of"] == str(issue.public_id)


def test_cost_explain_fifo_layers(ctx: dict[str, Any]) -> None:
    use_method(ctx, "fifo")
    first = move(ctx, "6", "50.00")
    second = move(ctx, "10", "56.00")
    issue = move(ctx, "-8")
    body = ok(call(ctx, "get", f"movements/{issue.public_id}/cost-explain"))
    assert body["method"] == "fifo"
    assert [(x["receipt"], x["qty"], x["unit_cost"], x["value"]) for x in body["layers"]] == [
        (str(first.public_id), "6", "50.000000", "300.00"),
        (str(second.public_id), "2", "56.000000", "112.00"),
    ]
    assert body["total_cost"] == "-412.00" and D(body["unit_cost"]) == D("51.5")


def test_changes_need_the_post_permission(ctx: dict[str, Any]) -> None:
    seller = User.objects.create_user("sal@refined.ca", name="Sal")
    OrganisationMember.objects.create(organisation=ctx["org"], user=seller, role="sales")
    client = Client()
    client.force_login(seller)
    assert call(ctx, "get", "costing-settings", client=client).status_code == 200
    body = {"method": "fifo", "per_location": False, "effective_from": "2028-01-01"}
    assert call(ctx, "put", "costing-settings", body, client=client).status_code == 403
    assert call(ctx, "post", "landed-costs", {}, client=client).status_code == 403


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    import yaml

    paths = set(yaml.safe_load(ctx["client"].get("/api/schema/").content)["paths"])
    for route in (
        "/api/v1/o/{org}/inventory/costing-settings",
        "/api/v1/o/{org}/inventory/landed-costs",
        "/api/v1/o/{org}/inventory/landed-costs/preview",
        "/api/v1/o/{org}/inventory/landed-costs/receipts",
        "/api/v1/o/{org}/inventory/landed-costs/{public_id}/reverse",
        "/api/v1/o/{org}/inventory/movements/{public_id}/cost-explain",
    ):
        assert route in paths, route
    results = run_sweep(urlconf=__name__)
    assert [(r.route, r.problems) for r in results if r.problems] == []
