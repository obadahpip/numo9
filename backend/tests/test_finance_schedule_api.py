"""FN-02-T14 — schedule APIs: ``…/schedule`` (+ ``?version``), ``…/schedule/versions``,
``…/recalculate/preview`` and ``…/recalculate`` (``finance.loans.manage`` for the commit),
``…/what-if``, ``…/schedule/export?export=pdf|xlsx``; OpenAPI; 402 without Finance; tenant sweep.
"""

from __future__ import annotations

import io
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.rbac.models import Role, RoleAssignment, RolePermission, RoleScope
from numo9.tenancy.models import OrganisationMember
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
        "base": f"/api/v1/o/{org.public_id}/finance/loans",
        "rbc": lender(org),
    }


def post(client: Client, url: str, data: dict[str, Any] | None = None) -> Any:
    return client.post(url, data or {}, content_type="application/json")


def loan(ctx: dict[str, Any], *, activate: bool = True, **fields: Any) -> str:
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
        "provision_accounts": True,
        **fields,
    }
    created = post(ctx["client"], ctx["base"], body)
    assert created.status_code == 201, created.content
    url = f"{ctx['base']}/{created.json()['id']}"
    if activate:
        done = post(ctx["client"], f"{url}/activate", {"disburse": True})
        assert done.status_code == 200, done.content
    return url


def test_schedule_of_an_active_loan(ctx: dict[str, Any]) -> None:
    url = loan(ctx)
    body = ctx["client"].get(f"{url}/schedule", {"as_of": "2027-06-15"}).json()
    assert body["kind"] == "periodic" and body["version"]["version"] == 1
    assert body["version"]["reason"] == "Initial schedule"
    lines = body["lines"]
    assert len(lines) == 60 and lines[0]["payment"] == "692.88" and lines[-1]["payment"] == "692.64"
    assert lines[0]["interest"] == "203.88" and lines[-1]["closing"] == "0.00"
    assert {ln["status"] for ln in lines} == {"scheduled"}
    summary = body["summary"]
    assert summary["payment"] == "692.88" and summary["total_interest"] == "6572.56"
    assert summary["payoff_date"] == "2031-11-01" and summary["interest_ytd_calendar"] == "1162.85"
    assert summary["count"] == 60 and summary["remaining_payments"] == 53
    # the same version on a second read, and ?version=1
    again = ctx["client"].get(f"{url}/schedule", {"version": "1"}).json()
    assert again["lines"] == lines
    assert ctx["client"].get(f"{url}/schedule", {"version": "9"}).status_code == 404
    assert ctx["client"].get(f"{url}/schedule", {"version": "x"}).status_code == 400


def test_a_draft_shows_a_live_preview(ctx: dict[str, Any]) -> None:
    url = loan(ctx, activate=False, payment_type="interest_only")
    body = ctx["client"].get(f"{url}/schedule").json()
    assert body["version"] is None and body["versions"] == 0
    assert body["lines"][0]["principal"] == "0.00"
    assert body["lines"][-1]["payment"] == "35203.88"


def test_recalculate_preview_then_commit(ctx: dict[str, Any]) -> None:
    url = loan(ctx)
    event = {
        "kind": "extra_payment",
        "date": "2027-06-01",
        "amount": "5000",
        "reason": "Bonus",
    }
    preview = post(ctx["client"], f"{url}/recalculate/preview", event)
    assert preview.status_code == 200, preview.content
    body = preview.json()
    assert body["kept"] == 6 and body["from_n"] == 7 and body["version"] is None
    diff = body["diff"]
    assert diff["first_changed"] == 7
    assert diff["changes"][0]["after"]["extra"] == "5000.00"
    assert float(diff["interest_saved"]) > 0 and diff["delta"]["count"] < 0
    assert ctx["client"].get(f"{url}/schedule").json()["version"]["version"] == 1  # unsaved
    done = post(ctx["client"], f"{url}/recalculate", event)
    assert done.status_code == 201, done.content
    assert done.json()["version"]["version"] == 2 and done.json()["version"]["reason"] == "Bonus"
    schedule = ctx["client"].get(f"{url}/schedule").json()
    assert schedule["version"]["version"] == 2 and schedule["lines"][6]["extra"] == "5000.00"
    versions = ctx["client"].get(f"{url}/schedule/versions").json()["results"]
    assert [v["version"] for v in versions] == [2, 1]
    assert versions[0]["event"]["kind"] == "extra_payment" and versions[0]["event"]["from_n"] == 7
    assert versions[0]["delta"]["total_interest"].startswith("-")
    assert versions[0]["changed_lines"] > 0 and versions[1]["delta"] is None


def test_recalculation_input_and_refusals(ctx: dict[str, Any]) -> None:
    url = loan(ctx)
    client = ctx["client"]
    bad = post(client, f"{url}/recalculate/preview", {"kind": "rate_change", "date": "2027-01-01"})
    assert bad.status_code == 400 and "new_rate" in bad.json()
    bad = post(client, f"{url}/recalculate/preview", {"kind": "restructure", "date": "2027-01-01"})
    assert bad.status_code == 400
    late = post(
        client,
        f"{url}/recalculate/preview",
        {"kind": "extra_payment", "date": "2040-01-01", "amount": "1"},
    )
    assert late.status_code == 409 and late.json()["code"] == "finance.schedule.refused"
    no_reason = post(
        client,
        f"{url}/recalculate",
        {"kind": "payment_holiday", "date": "2027-03-01", "payments": 1},
    )
    assert no_reason.status_code == 409
    assert no_reason.json()["code"] == "finance.schedule.reason_required"
    rate = post(
        client,
        f"{url}/recalculate",
        {"kind": "rate_change", "date": "2027-11-01", "new_rate": "7.5%", "reason": "Notice"},
    )
    assert rate.status_code == 201
    events = client.get(f"{url}/events").json()["results"]
    assert any(e["kind"] == "rate_change" and e["new_rate"] == "7.5000" for e in events)


def test_a_rate_change_event_recalculates_the_schedule(ctx: dict[str, Any]) -> None:
    url = loan(ctx)
    response = post(
        ctx["client"],
        f"{url}/events",
        {"kind": "rate_change", "date": "2027-03-01", "new_rate": "6.5", "reason": "Renegotiated"},
    )
    assert response.status_code == 201, response.content
    schedule = ctx["client"].get(f"{url}/schedule").json()
    assert schedule["version"]["version"] == 2 and schedule["version"]["reason"] == "Renegotiated"
    assert schedule["lines"][4]["payment"] != schedule["lines"][2]["payment"]  # re-amortised


def test_what_if(ctx: dict[str, Any]) -> None:
    url = loan(ctx)
    body = ctx["client"].get(f"{url}/what-if", {"extra": "692.88", "as_of": "2027-06-15"}).json()
    assert body["kept"] == 7 and body["payoff_date"] == "2029-07-01"
    assert body["payoff_date_before"] == "2031-11-01" and body["payments_saved"] == 28
    assert float(body["interest_saved"]) > 0
    start = body["start"]
    assert start["n"] == 8 and start["exact"] is True and start["regular"] == "692.88"
    assert len(start["dates"]) == 53 and body["lines"][0]["n"] == 8
    assert ctx["client"].get(f"{url}/what-if", {"extra": "-5"}).status_code == 400
    assert ctx["client"].get(f"{url}/what-if", {"extra": "abc"}).status_code == 400


def test_exports(ctx: dict[str, Any]) -> None:
    from openpyxl import load_workbook

    url = loan(ctx)
    pdf = ctx["client"].get(f"{url}/schedule/export", {"export": "pdf"})
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert 'filename="schedule-VL-2026-0418.pdf"' in pdf["Content-Disposition"]
    xlsx = ctx["client"].get(f"{url}/schedule/export", {"export": "xlsx"})
    assert xlsx.status_code == 200
    sheet = load_workbook(io.BytesIO(xlsx.content)).active
    rows = [list(r) for r in sheet.iter_rows(values_only=True)]
    header = next(i for i, r in enumerate(rows) if r and r[0] == "No.")
    first = rows[header + 1]
    assert first[0] == 1 and str(first[3]) == "692.88" and str(first[5]) == "203.88"
    assert len(rows) - header - 1 == 60
    assert ctx["client"].get(f"{url}/schedule/export", {"export": "doc"}).status_code == 400


def test_view_only_role_previews_but_cannot_commit(ctx: dict[str, Any]) -> None:
    url = loan(ctx)
    org = ctx["org"]
    viewer = User.objects.create_user("vic@maple.ca", name="Vic")
    OrganisationMember.objects.create(organisation=org, user=viewer, role="employee")
    role = Role.objects.create(scope=RoleScope.ORGANISATION, name="Loan viewer", organisation=org)
    RolePermission.objects.create(role=role, permission="finance.loans.view")
    RoleAssignment.objects.create(role=role, user=viewer, organisation=org)
    client = Client()
    client.force_login(viewer)
    event = {"kind": "extra_payment", "date": "2027-06-01", "amount": "100", "reason": "x"}
    assert client.get(f"{url}/schedule").status_code == 200
    assert client.get(f"{url}/what-if", {"extra": "10"}).status_code == 200
    assert post(client, f"{url}/recalculate/preview", event).status_code == 200
    assert post(client, f"{url}/recalculate", event).status_code == 403


def test_402_without_the_finance_product(ctx: dict[str, Any]) -> None:
    """Entitlements are cached until the transaction commits: the loan is made without the API and
    the subscription is in place before the first request."""
    from numo9.finance.disbursement import disburse
    from numo9.finance.status import activate
    from tests.finance_helpers import car_loan

    made = activate(disburse(car_loan(ctx["org"], contact=ctx["rbc"])))
    package("finance", ["accounting", "finance"], "Finance plus")
    subscribe(ctx["org"], package("starter", ["accounting", "tax"], "Starter"))
    client = ctx["client"]
    url = f"{ctx['base']}/{made.public_id}"
    for response in (
        client.get(f"{url}/schedule"),
        client.get(f"{url}/what-if"),
        post(client, f"{url}/recalculate", {"kind": "payment_holiday", "date": "2027-03-01"}),
    ):
        assert response.status_code == 402, response.content
        assert response.json()["code"] == "entitlement.feature_not_in_package"


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for tail in (
        "/schedule",
        "/schedule/versions",
        "/schedule/export",
        "/recalculate/preview",
        "/recalculate",
        "/what-if",
    ):
        assert f"/api/v1/o/{{org}}/finance/loans/{{public_id}}{tail}" in paths


def test_revolving_line_of_credit_statements(ctx: dict[str, Any]) -> None:
    url = loan(
        ctx,
        activate=False,
        type="line_of_credit",
        reference="LOC-1",
        principal="50000",
        nominal_annual_rate="7.45",
        is_revolving=True,
        daily_balance_basis=True,
        compounding="daily",
        payment_type="interest_only",
        first_payment_date="2027-01-31",
        disbursement_date="2027-01-04",
        term_months=None,
    )
    activated = post(ctx["client"], f"{url}/activate", {})
    assert activated.status_code == 200, activated.content
    bank = str(account(ctx["org"], "1010").public_id)
    for kind, date, amount in (
        ("draw", "2027-01-04", "20000"),
        ("draw", "2027-01-20", "5000"),
        ("repayment", "2027-02-10", "8000"),
        ("draw", "2027-02-28", "3000"),
        ("repayment", "2027-03-15", "10000"),
    ):
        done = post(
            ctx["client"],
            f"{url}/events",
            {"kind": kind, "date": date, "amount": amount, "account": bank},
        )
        assert done.status_code == 201, done.content
    body = ctx["client"].get(f"{url}/schedule", {"as_of": "2027-03-31"}).json()
    assert body["kind"] == "revolving"
    # the loc_daily reference fixture's interest, exactly
    assert [ln["interest"] for ln in body["lines"]] == ["126.55", "112.46", "91.85"]
    assert body["lines"][-1]["closing"] == "10000.00"
    assert ctx["client"].get(f"{url}/what-if").status_code == 409
