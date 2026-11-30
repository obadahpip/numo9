"""FN-01-T16 — audit hooks of the loan register: a loan's creation, term edits (old and new),
accounts created, disbursement, status changes, rate changes, fees and line-of-credit events are
in the audit log with their field diffs and readable labels; ``?scope=finance`` lists the
register's history in the audit viewer."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.contacts.models import Contact
from numo9.tenancy.context import org_context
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
        "audit": f"/api/v1/o/{org.public_id}/audit/events",
        "rbc": lender(org),
    }


def call(client: Client, method: str, url: str, data: Any = None) -> Any:
    response = getattr(client, method)(url, data or {}, content_type="application/json")
    assert response.status_code in (200, 201), response.content
    return response.json()


def test_loan_history_with_diffs_and_labels(ctx: dict[str, Any]) -> None:
    c, base, org = ctx["client"], ctx["base"], ctx["org"]
    loan = call(
        c,
        "post",
        base,
        {
            "type": "vehicle",
            "contact": str(ctx["rbc"].public_id),
            "reference": "VL-2026-0418",
            "principal": "35000",
            "nominal_annual_rate": "6.99",
            "term_months": 60,
            "disbursement_date": "2026-11-15",
            "first_payment_date": "2026-12-01",
            "bank_account": str(account(org, "1010").public_id),
            "provision_accounts": True,
        },
    )
    url = f"{base}/{loan['id']}"
    call(c, "patch", url, {"nominal_annual_rate": "7.25"})
    call(c, "post", f"{url}/activate", {"disburse": True})
    call(
        c,
        "post",
        f"{url}/events",
        {"kind": "rate_change", "date": "2027-03-01", "new_rate": "6.5", "reason": "Renegotiated"},
    )
    call(
        c,
        "post",
        f"{url}/events",
        {"kind": "fee", "date": "2026-11-15", "amount": "68", "description": "PPSA registration"},
    )
    call(c, "post", f"{url}/status", {"status": "written_off", "reason": "Vehicle stolen"})
    with org_context(org):
        Contact.objects.create(organisation=org, display_name="Unrelated", roles=["customer"])
    rows = call(c, "get", ctx["audit"], {"scope": "finance"})["results"]
    assert {r["record"]["type"] for r in rows} == {
        "finance.Loan",
        "finance.LoanRateChange",
        "finance.LoanFee",
        # the rate change recalculates the schedule (FN-02-T10/T14): versions 1 and 2 + event
        "finance.LoanScheduleVersion",
        "finance.LoanScheduleEvent",
    }
    actions = {r["action"]: r for r in rows}
    for action, label in (
        ("finance.loan.accounts_provisioned", "Loan accounts created"),
        ("finance.loan.disbursed", "Loan disbursed"),
        ("finance.loan.status_changed", "Loan status changed"),
    ):
        assert actions[action]["action_label"] == label
    assert actions["finance.loan.created"]["record"]["type_label"] == "Loan"
    edits = [r for r in rows if r["action"] == "finance.loan.updated"]
    rate = next(ch for r in edits for ch in r["changes"] if ch["field"] == "nominal_annual_rate")
    assert (rate["old"], rate["new"], rate["label"]) == (
        "6.9900",
        "7.2500",
        "Annual interest rate (%)",
    )
    status = next(
        ch
        for r in edits
        for ch in r["changes"]
        if ch["field"] == "status" and ch["new"] == "written_off"
    )
    assert status["old"] == "active"
    fee = actions["finance.loanfee.created"]
    assert {ch["field"] for ch in fee["changes"]} >= {"amount", "description", "treatment"}


def test_draw_and_repayment_are_audited(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    loc = call(
        c,
        "post",
        base,
        {
            "type": "line_of_credit",
            "contact": str(ctx["rbc"].public_id),
            "principal": "25000",
            "nominal_annual_rate": "8.7",
            "is_revolving": True,
            "daily_balance_basis": True,
            "compounding": "daily",
            "payment_type": "interest_only",
            "bank_account": str(account(ctx["org"], "1010").public_id),
            "provision_accounts": True,
        },
    )
    url = f"{base}/{loc['id']}"
    call(c, "post", f"{url}/activate")
    call(c, "post", f"{url}/events", {"kind": "draw", "date": "2026-11-03", "amount": "500"})
    call(c, "post", f"{url}/events", {"kind": "repayment", "date": "2026-11-20", "amount": "200"})
    rows = call(c, "get", ctx["audit"], {"scope": "finance"})["results"]
    labels = {r["action"]: r["action_label"] for r in rows}
    assert labels["finance.loan.drawn"] == "Drawn on the line of credit"
    assert labels["finance.loan.repaid"] == "Line of credit repaid"
    assert "finance.loanevent.created" in labels
