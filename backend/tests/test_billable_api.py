"""J-03-T07 — billable items API: GET /api/v1/o/<org>/invoices/<id>/billable-items (the
customer's unbilled items, filters, what the lines carry), POST (dry run = the running total,
add → 201 with the invoice), refusals (409 already billed, 400 rules), the project's unbilled
figures, permissions, another organisation's invoice 404, OpenAPI and the tenant sweep."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.tenancy.sweep import run_sweep
from tests.billable_helpers import approved_time, billing_books, draft_invoice
from tests.sales_helpers import sales_books
from tests.timesheet_helpers import member

pytestmark = pytest.mark.django_db
D = Decimal


def browser(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = billing_books()
    books["t1"] = approved_time(books["alex"], books["reno"], 120, task=books["demolition"])
    books["t2"] = approved_time(books["jo"], books["reno"], 90, task=books["cabinets"])
    books["fit_time"] = approved_time(books["alex"], books["fit"], 60)
    books["invoice"] = draft_invoice(books)
    org = books["org"].public_id
    books["url"] = f"/api/v1/o/{org}/invoices/{books['invoice'].public_id}/billable-items"
    books["owner_c"] = browser(books["owner"])
    return books


def post(ctx: dict[str, Any], body: dict[str, Any], client: Client | None = None) -> Any:
    return (client or ctx["owner_c"]).post(ctx["url"], body, content_type="application/json")


def key(entry: Any) -> str:
    return f"time:{entry.public_id}"


def test_list_the_customers_unbilled_items(ctx: dict[str, Any]) -> None:
    body = ctx["owner_c"].get(ctx["url"]).json()
    assert body["invoice"]["editable"] is True and body["invoice"]["currency"] == "CAD"
    assert body["invoice"]["customer"]["name"] == "ON Customer Ltd"
    assert [i["key"] for i in body["items"]] == [key(ctx["t1"]), key(ctx["t2"])]
    first = body["items"][0]
    assert first["project"]["code"] == "RENO-24" and first["task"]["name"] == "Demolition"
    assert (first["minutes"], first["rate"], first["cost"], first["who"]) == (
        120,
        "100.00",
        "200.00",
        "Alex Morin",
    )
    assert first["addable"] is True and first["problems"] == []
    assert body["totals"] == {"count": 2, "minutes": 210, "amount": "380.00"}
    assert body["billed"] == []
    only_time = ctx["owner_c"].get(ctx["url"], {"kinds": "expenses"}).json()
    assert only_time["items"] == []
    until = ctx["owner_c"].get(ctx["url"], {"until": "2026-11-01"}).json()
    assert until["items"] == []
    other = ctx["owner_c"].get(ctx["url"], {"project": str(ctx["fit"].public_id)}).json()
    assert other["items"] == []  # FIT-07 is another customer's


def test_dry_run_is_the_running_total_and_add_creates_the_lines(ctx: dict[str, Any]) -> None:
    body = {"items": [key(ctx["t1"]), key(ctx["t2"])], "grouping": "summary"}
    dry = post(ctx, {**body, "dry_run": True})
    assert dry.status_code == 200, dry.json()
    assert dry.json()["total"] == "380.00"
    assert [line["unit_price"] for line in dry.json()["lines"]] == ["380.0000"]
    assert "invoice" not in dry.json()
    added = post(ctx, body)
    assert added.status_code == 201, added.json()
    invoice = added.json()["invoice"]
    new_lines = invoice["lines"][1:]
    assert [line["net"] for line in new_lines] == ["380.00"]  # = the running total
    assert new_lines[0]["billable_key"]
    assert invoice["subtotal"] == "430.00"
    listed = ctx["owner_c"].get(ctx["url"]).json()
    assert listed["items"] == []  # billed entries excluded from the next pull
    assert [row["line"] for row in listed["billed"]] == [new_lines[0]["id"]] * 2


def test_already_billed_is_a_409_naming_the_items(ctx: dict[str, Any]) -> None:
    assert post(ctx, {"items": [key(ctx["t1"])]}).status_code == 201
    other = draft_invoice(ctx)
    url = f"/api/v1/o/{ctx['org'].public_id}/invoices/{other.public_id}/billable-items"
    again = ctx["owner_c"].post(url, {"items": [key(ctx["t1"])]}, content_type="application/json")
    assert again.status_code == 409
    assert again.json()["code"] == "billable.already_billed"
    assert again.json()["params"]["items"] == [key(ctx["t1"])]


def test_rule_refusals_are_400(ctx: dict[str, Any]) -> None:
    other = post(ctx, {"items": [key(ctx["fit_time"])]})
    assert (other.status_code, other.json()["code"]) == (400, "billable.contact_mismatch")
    bad = post(ctx, {"items": ["time:nope"]})
    assert (bad.status_code, bad.json()["code"]) == (400, "billable.unknown_item")
    empty = post(ctx, {"items": []})
    assert (empty.status_code, empty.json()["code"]) == (400, "billable.no_items")
    grouping = post(ctx, {"items": [key(ctx["t1"])], "grouping": "week"})
    assert grouping.status_code == 400 and "grouping" in grouping.json()
    account = post(ctx, {"items": [key(ctx["t1"])], "account": str(ctx["t1"].public_id)})
    assert account.status_code == 400 and "account" in account.json()


def test_project_unbilled(ctx: dict[str, Any]) -> None:
    url = f"/api/v1/o/{ctx['org'].public_id}/projects/{ctx['reno'].public_id}/unbilled"
    body = ctx["owner_c"].get(url).json()
    assert body["customer"]["name"] == "ON Customer Ltd"
    assert body["time"] == {"count": 2, "minutes": 210, "amount": "380.00"}
    assert body["expenses"] == {"count": 0, "amounts": []}
    post(ctx, {"items": [key(ctx["t1"])]})
    assert ctx["owner_c"].get(url).json()["time"]["minutes"] == 90


def test_permissions_and_other_organisations(ctx: dict[str, Any]) -> None:
    employee = browser(ctx["alex"])
    assert employee.get(ctx["url"]).status_code == 403
    assert post(ctx, {"items": [key(ctx["t1"])]}, employee).status_code == 403
    stranger_books = sales_books("Elsewhere Ltd")
    stranger = browser(member(stranger_books["org"], "x@elsewhere.ca", "X", "owner"))
    url = (
        f"/api/v1/o/{stranger_books['org'].public_id}/invoices/"
        f"{ctx['invoice'].public_id}/billable-items"
    )
    assert stranger.get(url).status_code == 404


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["owner_c"].get("/api/schema/", {"format": "json"}).json()["paths"]
    assert "/api/v1/o/{org}/invoices/{public_id}/billable-items" in paths
    assert "/api/v1/o/{org}/projects/{public_id}/unbilled" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.billing_sweep_urls")
    assert len(results) == 2
    assert [r.problems for r in results if not r.ok] == []
