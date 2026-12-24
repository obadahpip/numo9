"""FN-01-T11 — loans API ``/api/v1/o/<org>/finance/loans``: CRUD while draft, account preview and
confirm, activate (with the disbursement), status changes, events (draws, repayments, rate
changes, fees), existing-loan opening balance; feature key finance.loans (402 without the Finance
product), permissions finance.loans.view / .manage; OpenAPI; tenant sweep."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.accounts.models import User
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.finance_helpers import account, chart_org, lender
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    return {
        "org": org,
        "client": client,
        "who": who,
        "base": f"/api/v1/o/{org.public_id}/finance/loans",
        "rbc": lender(org),
    }


def post(client: Client, url: str, data: dict[str, Any] | None = None) -> Any:
    return client.post(url, data or {}, content_type="application/json")


def patch(client: Client, url: str, data: dict[str, Any]) -> Any:
    return client.patch(url, data, content_type="application/json")


def car(ctx: dict[str, Any], **fields: Any) -> dict[str, Any]:
    body = {
        "type": "vehicle",
        "contact": str(ctx["rbc"].public_id),
        "reference": "VL-2026-0418",
        "principal": "35000",
        "nominal_annual_rate": "6.99%",
        "term_months": 60,
        "payment_frequency": "monthly",
        "disbursement_date": "2026-11-15",
        "first_payment_date": "2026-12-01",
        "bank_account": str(account(ctx["org"], "1010").public_id),
        **fields,
    }
    response = post(ctx["client"], ctx["base"], body)
    assert response.status_code == 201, response.content
    return dict(response.json())


def test_flow_create_preview_confirm_activate_disburse(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    preview = post(
        client,
        f"{base}/account-preview",
        {"type": "vehicle", "contact": str(ctx["rbc"].public_id)},
    ).json()
    assert preview["needs_confirmation"] is True
    assert preview["accounts"][0]["name"] == "Vehicle loan — RBC Royal Bank"
    loan = car(ctx, provision_accounts=True)
    assert loan["nominal_annual_rate"] == "6.9900" and loan["status"] == "draft"
    assert loan["label"] == "Vehicle loan — RBC Royal Bank"
    assert loan["loan_account"]["code"] == "2701"
    assert loan["interest_account"]["code"] == "6050"
    url = f"{base}/{loan['id']}"
    assert patch(client, url, {"nominal_annual_rate": "0.0725"}).json()["nominal_annual_rate"] == (
        "7.2500"
    )
    activated = post(client, f"{url}/activate", {"disburse": True})
    assert activated.status_code == 200, activated.content
    body = activated.json()
    assert body["status"] == "active" and body["terms_locked"] is True
    assert body["disbursement"]["entry"]["number"] and body["balance"] == "35000.00"
    locked = patch(client, url, {"principal": "30000"})
    assert locked.status_code == 409 and locked.json()["code"] == "finance.loan.terms_locked"
    assert patch(client, url, {"security_note": "2026 Ford Transit"}).status_code == 200
    again = post(client, f"{url}/disbursement", {"not_duplicate": True})
    assert again.status_code == 409 and again.json()["code"] == "finance.loan.already_disbursed"
    events = client.get(f"{url}/events").json()["results"]
    assert [e["kind"] for e in events][:1] == ["disbursement"]
    assert "status" in [e["kind"] for e in events]
    rate = post(
        client,
        f"{url}/events",
        {"kind": "rate_change", "date": "2027-03-01", "new_rate": "6.5", "reason": "Renegotiated"},
    )
    assert rate.status_code == 201, rate.content
    fee = post(
        client,
        f"{url}/events",
        {
            "kind": "fee",
            "date": "2026-11-15",
            "amount": "68",
            "description": "PPSA registration",
            "treatment": "expense",
        },
    )
    assert fee.status_code == 201, fee.content
    kinds = [e["kind"] for e in fee.json()["results"]]
    assert {"rate_change", "fee", "disbursement"} <= set(kinds)
    refused = post(client, f"{url}/status", {"status": "paid_off"})
    assert refused.status_code == 409
    assert refused.json()["code"] == "finance.loan.balance_outstanding"
    written = post(client, f"{url}/status", {"status": "written_off", "reason": "Vehicle stolen"})
    assert written.json()["status"] == "written_off"


def test_validation_answers_400_with_codes(ctx: dict[str, Any]) -> None:
    response = post(
        ctx["client"],
        ctx["base"],
        {
            "principal": "35000",
            "nominal_annual_rate": "6.99",
            "term_months": 60,
            "balloon_amount": "40000",
            "disbursement_date": "2026-12-15",
            "first_payment_date": "2026-12-01",
        },
    )
    assert response.status_code == 400
    body = response.json()
    assert set(body) == {"balloon_amount", "first_payment_date"}
    assert "less than the amount" in body["balloon_amount"][0]
    bad_rate = post(ctx["client"], ctx["base"], {"principal": "1", "nominal_annual_rate": "abc"})
    assert bad_rate.status_code == 400 and "nominal_annual_rate" in bad_rate.json()
    assert post(ctx["client"], ctx["base"], {"nominal_annual_rate": "5"}).status_code == 400


def test_list_filters_search_and_counts(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    car(ctx)
    other = car(ctx, type="equipment", reference="EQ-77120", contact=None, name="Lathe financing")
    body = client.get(base).json()
    assert body["count"] == 2 and body["status_counts"]["draft"] == 2
    assert [r["reference"] for r in client.get(base, {"q": "eq-771"}).json()["results"]] == [
        "EQ-77120"
    ]
    assert client.get(base, {"q": "RBC"}).json()["count"] == 1
    assert client.get(base, {"q": "equipment"}).json()["count"] == 1
    assert client.get(base, {"type": "vehicle"}).json()["count"] == 1
    assert client.get(base, {"status": "active"}).json()["count"] == 0
    assert client.get(base, {"status": "closed"}).status_code == 400
    row = client.get(base, {"q": "Lathe"}).json()["results"][0]
    assert (row["id"], row["label"], row["balance"], row["status"]) == (
        other["id"],
        "Lathe financing",
        "0.00",
        "draft",
    )
    # The first payment (1 Dec 2026, monthly) while it is ahead, else the next monthly date.
    today, due = timezone.localdate(), dt.date(2026, 12, 1)
    while due < today:
        due = dt.date(due.year + due.month // 12, due.month % 12 + 1, 1)
    assert row["next_payment_date"] == due.isoformat()
    assert client.delete(f"{base}/{other['id']}").status_code == 204
    assert client.get(base).json()["count"] == 1


def test_revolving_events_and_opening_balance(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    loc = car(
        ctx,
        type="line_of_credit",
        is_revolving=True,
        daily_balance_basis=True,
        compounding="daily",
        payment_type="interest_only",
        principal="25000",
        term_months=None,
        disbursement_date=None,
        first_payment_date=None,
        provision_accounts=True,
    )
    url = f"{base}/{loc['id']}"
    assert post(client, f"{url}/activate").status_code == 200
    drawn = post(client, f"{url}/events", {"kind": "draw", "date": "2026-11-03", "amount": "12400"})
    assert drawn.status_code == 201, drawn.content
    assert client.get(url).json()["balance"] == "12400.00"
    over = post(client, f"{url}/events", {"kind": "draw", "date": "2026-11-04", "amount": "13000"})
    assert over.status_code == 409 and over.json()["code"] == "finance.loan.over_limit"
    post(client, f"{url}/events", {"kind": "repayment", "date": "2026-11-20", "amount": "2400"})
    assert client.get(url).json()["balance"] == "10000.00"

    existing = car(
        ctx,
        type="equipment",
        principal="48000",
        term_months=36,
        disbursement_date="2025-12-15",
        first_payment_date="2026-01-15",
        provision_accounts=True,
    )
    opened = post(
        client,
        f"{base}/{existing['id']}/opening-balance",
        {
            "balance": "36912.40",
            "as_of": "2026-10-31",
            "next_payment_date": "2026-11-15",
            "remaining_payments": 26,
            "offset_account": str(account(ctx["org"], "2710").public_id),
        },
    )
    assert opened.status_code == 200, opened.content
    body = opened.json()
    assert (body["balance"], body["is_existing"], body["opening"]["source"]) == (
        "36912.40",
        True,
        "posted",
    )


def test_402_without_the_finance_product(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    package("finance", ["accounting", "finance"], "Finance plus")
    subscribe(ctx["org"], package("starter", ["accounting", "tax"], "Starter"))
    for response in (client.get(base), post(client, base, {"principal": "1"})):
        assert response.status_code == 402, response.content
        payload = response.json()
        assert payload["code"] == "entitlement.feature_not_in_package"
        assert payload["product"] == "finance"


def test_employee_neither_reads_nor_changes(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("lee@maple.ca", name="Lee")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    client = Client()
    client.force_login(clerk)
    assert client.get(ctx["base"]).status_code == 403
    assert post(client, ctx["base"], {"principal": "1"}).status_code == 403


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in ("loans", "loans/account-preview"):
        assert f"/api/v1/o/{{org}}/finance/{route}" in paths
    for tail in (
        "",
        "/accounts",
        "/activate",
        "/status",
        "/archive",
        "/restore",
        "/disbursement",
        "/opening-balance",
        "/events",
        "/documents",
    ):
        assert f"/api/v1/o/{{org}}/finance/loans/{{public_id}}{tail}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.finance_sweep_urls")
    # 13 loan endpoints (FN-01) + 6 schedule endpoints (FN-02-T14) + 9 posting endpoints (FN-03-T13)
    # + the credit-terms accounts (FN-04-T11) + 11 credit-terms interest endpoints (FN-04-T12)
    # + the tax-adjustment suggestion of the finance reports (FN-05-T11)
    assert len(results) == 41
    assert [r.problems for r in results if not r.ok] == []


def test_other_organisation_ids_are_not_found(ctx: dict[str, Any]) -> None:
    loan = car(ctx)
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    stranger = User.objects.create_user("x@north.ca", name="X")
    OrganisationMember.objects.create(organisation=other, user=stranger, role="owner")
    client = Client()
    client.force_login(stranger)
    assert client.get(f"/api/v1/o/{other.public_id}/finance/loans/{loan['id']}").status_code == 404
