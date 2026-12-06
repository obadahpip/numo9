"""G-09-T27 — API /api/v1/o/<org>/tax-payments/obligations/ and /payments/ (create, approve,
cancel, record, status), permissions tax.payments.view / initiate / approve, feature
tax.payments (payroll obligations also need payroll). Acceptance: a gated organisation → 402
with the product; tenant sweep clean."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from freezegun import freeze_time

from numo9.accounts.models import User
from numo9.rbac.models import ApprovalLimit
from numo9.taxpayments.models import TaxPayment
from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
from numo9.taxproviders.poller import poll_due
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.taxpayment_flow_helpers import ready
from tests.taxpayment_helpers import obligation

pytestmark = pytest.mark.django_db


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def member(org: Any, email: str, role: str, limit: str | None = None) -> User:
    user = User.objects.create_user(email, name=email.split("@")[0].title())
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    if limit is not None:
        with org_context(org):
            ApprovalLimit.objects.create(
                organisation=org, user=user, doc_type="tax_payment", max_amount=Decimal(limit)
            )
    return user


@pytest.fixture(autouse=True)
def frozen() -> Any:
    with freeze_time("2026-10-20 15:00:00", tick=True):
        yield


@pytest.fixture
def ctx() -> dict[str, Any]:
    c = ready()
    c["base"] = f"/api/v1/o/{c['org'].public_id}/tax-payments"
    c["client"] = browser(c["owner"])
    return c


def test_list_tabs_pay_double_submit_status_and_detail(ctx: dict[str, Any]) -> None:
    client, base, obl = ctx["client"], ctx["base"], ctx["obl"]
    listed = client.get(f"{base}/obligations/").json()
    [row] = listed["results"]
    assert (row["id"], row["tab"], row["balance"], row["payable"]) == (
        str(obl.public_id),
        "owing",
        "1234.56",
        True,
    )
    assert listed["counts"] == {"owing": 1, "scheduled": 0, "in_progress": 0, "paid": 0}
    assert listed["owing_total"] == "1234.56"
    assert listed["route"]["route"] == "provider" and listed["route"]["provider_key"] == "stub"
    assert listed["can"] == {"initiate": True, "approve": True}
    detail = client.get(f"{base}/obligations/{obl.public_id}").json()
    assert detail["preflight"]["can_pay"] is True
    assert detail["assisted"]["program_account"] == "123456782RT0001"

    body = {"obligation": str(obl.public_id), "source_account": str(ctx["bank"].public_id)}
    first = client.post(f"{base}/payments/", body, "application/json")
    assert first.status_code == 201, first.json()
    payment = first.json()["payment"]
    assert (payment["status"], payment["amount"], first.json()["send_error"]) == (
        "submitted",
        "1234.56",
        None,
    )
    second = client.post(f"{base}/payments/", body, "application/json")  # double click
    assert second.status_code == 200
    assert second.json()["created"] is False
    assert second.json()["payment"]["id"] == payment["id"]
    assert "already in progress" in second.json()["message"]
    with org_context(ctx["org"]):
        assert TaxPayment.objects.count() == 1

    tabs = client.get(f"{base}/obligations/", {"tab": "in_progress"}).json()
    assert [r["id"] for r in tabs["results"]] == [str(obl.public_id)]
    assert tabs["results"][0]["in_flight"]["status"] == "submitted"

    with org_context(ctx["org"]):
        StubTaxPaymentProvider().force(payment["provider_ref"], "confirm")
    with freeze_time("2026-10-20 15:06:00", tick=True):
        poll_due()
    state = client.get(f"{base}/payments/{payment['id']}/status").json()
    assert (state["status"], state["final"]) == ("confirmed", True)
    shown = client.get(f"{base}/payments/{payment['id']}").json()
    assert [(e["from"], e["to"]) for e in shown["timeline"]] == [
        (None, "initiated"),
        ("initiated", "submitted"),
        ("submitted", "confirmed"),
    ]
    assert shown["journal"]["number"] is not None
    assert shown["confirmation_no"] and shown["can"]["cancel"] is False
    paid = client.get(f"{base}/obligations/", {"tab": "paid"}).json()
    assert [r["status"] for r in paid["results"]] == ["paid"]
    again = client.post(f"{base}/payments/", body, "application/json")  # second pay refused
    assert again.status_code == 400
    assert again.json()["code"] == "taxpayments.preflight"
    assert any(c["key"] == "amount" and c["severity"] == "error" for c in again.json()["checks"])
    listed_payments = client.get(f"{base}/payments/").json()["results"]
    assert [p["id"] for p in listed_payments] == [payment["id"]]


def test_approval_cancel_record_and_retry(ctx: dict[str, Any]) -> None:
    base, obl, org = ctx["base"], ctx["obl"], ctx["org"]
    sara = member(org, "sara@maple.ca", "accountant_delegate", "500.00")
    as_sara = browser(sara)
    created = as_sara.post(
        f"{base}/payments/", {"obligation": str(obl.public_id)}, "application/json"
    )
    assert created.status_code == 201
    pay = created.json()["payment"]
    assert pay["status"] == "awaiting_approval"
    assert as_sara.get(f"{base}/payments/{pay['id']}").json()["can"]["approve"] is False
    selfish = as_sara.post(f"{base}/payments/{pay['id']}/approve")
    assert selfish.status_code == 403  # no approve permission, and never one's own
    approved = ctx["client"].post(f"{base}/payments/{pay['id']}/approve")
    assert approved.status_code == 200, approved.json()
    assert approved.json()["payment"]["status"] == "submitted"
    assert approved.json()["payment"]["approved_by"]["name"] == "Omar Haddad"

    with org_context(org):
        StubTaxPaymentProvider().force(approved.json()["payment"]["provider_ref"], "fail")
    with freeze_time("2026-10-20 15:06:00", tick=True):
        poll_due()
    failed = ctx["client"].get(f"{base}/payments/{pay['id']}").json()
    assert failed["status"] == "failed" and failed["can"]["retry"] is True
    assert failed["next_step"]["route"] == "assisted"
    retry = ctx["client"].post(f"{base}/payments/{pay['id']}/retry", {}, "application/json")
    assert retry.status_code == 201 and retry.json()["payment"]["attempt_no"] == 2
    new_id = retry.json()["payment"]["id"]

    refused = ctx["client"].post(
        f"{base}/obligations/{obl.public_id}/record",
        {
            "paid_on": "2026-10-19",
            "confirmation_no": "CRA-1",
            "source_account": str(ctx["bank"].public_id),
        },
        "application/json",
    )
    assert refused.status_code == 400
    assert "already in progress" in refused.json()["obligation"][0]
    cancelled = ctx["client"].post(
        f"{base}/payments/{new_id}/cancel", {"reason": "Paid on the CRA site"}, "application/json"
    )
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    recorded = ctx["client"].post(
        f"{base}/obligations/{obl.public_id}/record",
        {
            "paid_on": "2026-10-19",
            "confirmation_no": "CRA-1",
            "source_account": str(ctx["bank"].public_id),
        },
        "application/json",
    )
    assert recorded.status_code == 201, recorded.json()
    assert (recorded.json()["status"], recorded.json()["route"]) == ("confirmed", "assisted")
    assert recorded.json()["journal"] is not None


def test_bank_file_download_and_confirm(settings: Any) -> None:
    from tests.eft_helpers import originator
    from tests.taxprovider_helpers import route

    settings.NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES = True
    c = ready(route_kind="none")
    org = c["org"]
    route(
        org,
        "bank_file",
        bank_file_format="cpa005",
        bank_file_originator=originator(org),
        source_account=c["bank"],
    )
    client, base = browser(c["owner"]), f"/api/v1/o/{org.public_id}/tax-payments"
    created = client.post(
        f"{base}/payments/", {"obligation": str(c["obl"].public_id)}, "application/json"
    )
    assert created.status_code == 201, created.json()
    pay = created.json()["payment"]
    assert (pay["status"], pay["route"], pay["can"]["download_bank_file"]) == (
        "initiated",
        "bank_file",
        True,
    )
    file = client.get(f"{base}/payments/{pay['id']}/bank-file")
    assert file.status_code == 200 and "attachment" in file["Content-Disposition"]
    assert client.get(f"{base}/payments/{pay['id']}/status").json()["status"] == "submitted"
    done = client.post(
        f"{base}/payments/{pay['id']}/bank-confirm",
        {"bank_reference": "RBC-778"},
        "application/json",
    )
    assert done.status_code == 200 and done.json()["status"] == "confirmed"


def test_assisted_only_organisation_records_instead_of_paying() -> None:
    c = ready(route_kind="assisted")
    client, base = browser(c["owner"]), f"/api/v1/o/{c['org'].public_id}/tax-payments"
    refused = client.post(
        f"{base}/payments/", {"obligation": str(c["obl"].public_id)}, "application/json"
    )
    assert refused.status_code == 400
    assert refused.json()["route"] == [
        "This organisation pays on the CRA or Revenu Québec site: record the payment here."
    ]


def test_permissions_402_and_payroll_gate(ctx: dict[str, Any]) -> None:
    base, org = ctx["base"], ctx["org"]
    clerk = member(org, "pat@maple.ca", "employee")
    assert browser(clerk).get(f"{base}/obligations/").status_code == 403
    payroll = obligation(
        org,
        kind="payroll_remittance",
        program_account="123456782RP0001",
        label="Source deductions — October 2026",
        natural_key="payroll_remittance:test",
    )
    subscribe(org, package("tax_only", ["accounting", "tax"]))
    listed = ctx["client"].get(f"{base}/obligations/").json()
    assert [r["kind"] for r in listed["results"]] == ["gst_hst"]
    [gate] = listed["gated"]
    assert (gate["product"], gate["hidden"]) == ("payroll", 1)
    detail = ctx["client"].get(f"{base}/obligations/{payroll.public_id}")
    assert detail.status_code == 402 and detail.json()["product"] == "payroll"
    pay = ctx["client"].post(
        f"{base}/payments/", {"obligation": str(payroll.public_id)}, "application/json"
    )
    assert pay.status_code == 402 and pay.json()["feature"] == "payroll.core.write"

    other = ready("Payroll Only Ltd.")
    subscribe(other["org"], package("payroll_only", ["payroll"]))
    gated = browser(other["owner"]).get(
        f"/api/v1/o/{other['org'].public_id}/tax-payments/obligations/"
    )
    assert gated.status_code == 402 and gated.json()["feature"] == "tax.payments.read"
    assert gated.json()["product"] == "tax"


def test_another_organisations_records_are_not_found(ctx: dict[str, Any]) -> None:
    other = ready("Other Ltd.")
    base = f"/api/v1/o/{other['org'].public_id}/tax-payments"
    client = browser(other["owner"])
    assert client.get(f"{base}/obligations/{ctx['obl'].public_id}").status_code == 404


def test_tenant_sweep_and_openapi(ctx: dict[str, Any]) -> None:
    results = run_sweep(urlconf="tests.taxpayments_sweep_urls")
    assert len(results) == 12
    assert [r.problems for r in results if not r.ok] == []
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    base = "/api/v1/o/{org}/tax-payments/"
    for route in (
        "obligations/",
        "obligations/{public_id}",
        "obligations/{public_id}/record",
        "payments/",
        "payments/{public_id}",
        "payments/{public_id}/status",
        "payments/{public_id}/approve",
        "payments/{public_id}/cancel",
        "payments/{public_id}/retry",
    ):
        assert f"{base}{route}" in paths, route
