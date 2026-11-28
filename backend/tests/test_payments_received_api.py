"""D-05-T08 — the payments received and customer credits API: the allocation table's open
invoices (oldest due first, the auto-allocate suggestion, the customer's credit), record a payment
auto-allocated or with a plan (an overpayment kept as a credit), over-allocation refused, list with
status counts and search, unallocate / reallocate / allocate, delete = void (reason needed; a
reconciled payment is a 409 naming the reconciliation), credits listed, applied to two invoices
(the invoice balance falls) and refunded; the bank lock date's 409; permissions, the OpenAPI
schema, the tenant sweep, the permission and feature-key checks."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client

from numo9.accounts.models import User
from numo9.banking.reconciliation.find import find_and_match
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.reconciliation_helpers import DAY, books, invoice, line

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    made = books()
    client = Client()
    client.force_login(made["owner"])
    org = made["org"].public_id
    return {
        **made,
        "client": client,
        "base": f"/api/v1/o/{org}/payments-received",
        "credits": f"/api/v1/o/{org}/credits",
        "invoices": f"/api/v1/o/{org}/invoices",
        "customer": made["customers"]["ON"],
    }


def post(client: Client, url: str, data: dict[str, Any] | None = None) -> Any:
    return client.post(url, data or {}, content_type="application/json")


def payment(ctx: dict[str, Any], amount: str, **over: Any) -> dict[str, Any]:
    return {
        "customer": str(ctx["customer"].public_id),
        "bank_account": str(ctx["bank"].public_id),
        "date": DAY.isoformat(),
        "amount": amount,
        "reference": "E-transfer 4471",
        **over,
    }


def amount_due(ctx: dict[str, Any], owed: Any) -> str:
    shown = ctx["client"].get(f"{ctx['invoices']}/{owed.public_id}").json()
    return str(shown["amount_due"])


def test_open_invoices_record_auto_allocated_with_credit(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    late = invoice(ctx, "100.00", due=DAY + dt.timedelta(days=30))  # 113.00
    early = invoice(ctx, "200.00", due=DAY)  # 226.00
    table = client.get(
        f"{base}/open-invoices", {"customer": str(ctx["customer"].public_id), "amount": "300.00"}
    ).json()
    assert [(r["id"], r["amount_due"], r["suggested"]) for r in table["results"]] == [
        (str(early.public_id), "226.00", "226.00"),
        (str(late.public_id), "113.00", "74.00"),
    ]
    assert table["credit_available"] == "0.00"
    made = post(client, base, payment(ctx, "400.00"))  # auto: both paid, 61.00 credit
    assert made.status_code == 201, made.content
    body = made.json()
    assert (body["amount"], body["allocated"], body["credit_created"]) == (
        "400.00",
        "339.00",
        "61.00",
    )
    assert [a["invoice"]["id"] for a in body["allocations"]] == [
        str(early.public_id),
        str(late.public_id),
    ]
    assert body["credits"][0]["source"] == "overpayment"
    assert body["journal"] and body["reconciled"] is None
    assert client.get(f"{ctx['invoices']}/{early.public_id}").json()["status"] == "paid"
    after = client.get(f"{base}/open-invoices", {"customer": str(ctx["customer"].public_id)})
    assert after.json() == {**after.json(), "results": [], "credit_available": "61.00"}

    listed = client.get(base, {"q": "4471"}).json()
    assert [r["id"] for r in listed["results"]] == [body["id"]]
    assert listed["counts"] == {"posted": 1, "void": 0}
    assert client.get(base, {"q": "400.00"}).json()["count"] == 1
    assert client.get(base, {"status": "void"}).json()["count"] == 0
    assert client.get(f"{base}/{body['id']}").json()["allocated"] == "339.00"


def test_plan_over_allocation_and_prepayment(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    owed = invoice(ctx, "100.00")  # 113.00
    plan = [{"invoice": str(owed.public_id), "amount": "120.00"}]
    over = post(client, base, payment(ctx, "200.00", allocations=plan))
    assert (over.status_code, over.json()["code"]) == (400, "sales.allocation.over_invoice")
    assert client.get(base).json()["count"] == 0  # nothing written
    part = post(
        client,
        base,
        payment(ctx, "50.00", allocations=[{"invoice": str(owed.public_id), "amount": "50.00"}]),
    )
    assert part.status_code == 201 and part.json()["credit_created"] == "0.00"
    assert amount_due(ctx, owed) == "63.00"
    kept = post(client, base, payment(ctx, "80.00", allocations=[]))  # all of it a credit
    assert kept.json()["credits"][0]["source"] == "prepayment"
    assert kept.json()["credit_created"] == "80.00"
    zero = post(client, base, payment(ctx, "0.00"))
    assert zero.json()["code"] == "sales.payment.not_positive"
    missing = post(client, base, payment(ctx, "1.00", bank_account=str(ctx["customer"].public_id)))
    assert missing.status_code == 400 and "bank_account" in missing.json()


def test_unallocate_reallocate_allocate(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    first = invoice(ctx, "100.00", due=DAY)  # 113.00
    second = invoice(ctx, "100.00", due=DAY + dt.timedelta(days=5))  # 113.00
    plan = [{"invoice": str(first.public_id), "amount": "113.00"}]
    paid = post(client, base, payment(ctx, "113.00", allocations=plan)).json()
    url = f"{base}/{paid['id']}"
    allocation = paid["allocations"][0]["id"]
    moved = post(
        client,
        f"{url}/reallocate",
        {
            "allocation": allocation,
            "reason": "Wrong invoice",
            "allocations": [{"invoice": str(second.public_id), "amount": "113.00"}],
        },
    )
    assert moved.status_code == 200, moved.content
    rows = moved.json()["allocations"]
    assert [(r["invoice"]["id"], bool(r["removed_at"])) for r in rows] == [
        (str(first.public_id), True),
        (str(second.public_id), False),
    ]
    assert (amount_due(ctx, first), amount_due(ctx, second)) == ("113.00", "0.00")
    again = post(client, f"{url}/unallocate", {"allocation": allocation})
    assert (again.status_code, again.json()["code"]) == (409, "sales.allocation.already_removed")
    freed = post(client, f"{url}/unallocate", {"allocation": rows[1]["id"], "reason": "Hold"})
    assert freed.json()["unallocated"] == "113.00"
    over = post(
        client,
        f"{url}/allocate",
        {"allocations": [{"invoice": str(first.public_id), "amount": "113.01"}]},
    )
    assert over.json()["code"] in ("sales.allocation.over_source", "sales.allocation.over_invoice")
    done = post(
        client,
        f"{url}/allocate",
        {"allocations": [{"invoice": str(first.public_id), "amount": "113.00"}]},
    )
    assert done.status_code == 200 and done.json()["unallocated"] == "0.00"
    assert amount_due(ctx, first) == "0.00"
    unknown = post(client, f"{url}/unallocate", {"allocation": paid["id"]})
    assert unknown.status_code == 400 and "allocation" in unknown.json()


def test_delete_voids_and_reconciled_is_409(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    owed = invoice(ctx, "100.00")
    paid = post(client, base, payment(ctx, "113.00")).json()
    url = f"{base}/{paid['id']}"
    no_reason = client.delete(url)
    assert (no_reason.status_code, no_reason.json()["code"]) == (
        400,
        "sales.payment.reason_required",
    )
    gone = client.delete(url, {"reason": "Bounced"}, content_type="application/json")
    assert gone.status_code == 200, gone.content
    assert (gone.json()["status"], gone.json()["allocated"]) == ("void", "0.00")
    assert amount_due(ctx, owed) == "113.00"
    twice = client.delete(f"{url}?reason=Again")
    assert (twice.status_code, twice.json()["code"]) == (409, "sales.payment.void")
    assert client.get(base).json()["counts"] == {"posted": 0, "void": 1}

    other = invoice(ctx, "100.00")
    stmt = line(ctx, "113.00", "MOBILE DEPOSIT")
    match = find_and_match([stmt], invoices=[(other, Decimal("113.00"))], user=ctx["owner"])
    with org_context(ctx["org"]):
        reconciled = other.allocations.get().payment
    shown = client.get(f"{base}/{reconciled.public_id}").json()
    assert shown["reconciled"]["id"] == str(match.public_id)
    refused = client.delete(f"{base}/{reconciled.public_id}?reason=Bounced")
    assert refused.status_code == 409
    error = refused.json()
    assert error["code"] == "sales.payment.reconciled"
    assert error["params"]["reconciliation"] == str(match.public_id)
    assert "Unreconcile it first" in error["detail"]


def test_credits_apply_reduces_balance_and_refund(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["credits"]
    post(client, ctx["base"], payment(ctx, "300.00"))  # no invoice: a prepayment
    listed = client.get(base, {"customer": str(ctx["customer"].public_id)}).json()
    assert (listed["count"], listed["total_remaining"]) == (1, "300.00")
    credit = listed["results"][0]
    assert (credit["source"], credit["remaining"]) == ("prepayment", "300.00")
    url = f"{base}/{credit['id']}"
    first = invoice(ctx, "100.00", due=DAY)
    second = invoice(ctx, "100.00", due=DAY + dt.timedelta(days=3))
    panel = client.get(f"{url}/invoices").json()
    assert panel["remaining"] == "300.00"
    assert [r["id"] for r in panel["results"]] == [str(first.public_id), str(second.public_id)]
    over = post(
        client,
        f"{url}/apply",
        {
            "applications": [
                {"invoice": str(first.public_id), "amount": "113.00"},
                {"invoice": str(second.public_id), "amount": "150.00"},
            ]
        },
    )
    assert (over.status_code, over.json()["code"]) == (400, "sales.allocation.over_invoice")
    assert amount_due(ctx, first) == "113.00"  # all or nothing
    applied = post(
        client,
        f"{url}/apply",
        {
            "applications": [
                {"invoice": str(first.public_id), "amount": "113.00"},
                {"invoice": str(second.public_id), "amount": "100.00"},
            ]
        },
    )
    assert applied.status_code == 200, applied.content
    assert (applied.json()["applied"], applied.json()["remaining"]) == ("213.00", "87.00")
    assert (amount_due(ctx, first), amount_due(ctx, second)) == ("0.00", "13.00")
    too_much = {"bank_account": str(ctx["bank"].public_id), "date": DAY.isoformat()}
    refused = post(client, f"{url}/refund", {**too_much, "amount": "87.01"})
    assert refused.json()["code"] == "sales.credit.over_refund"
    refunded = post(client, f"{url}/refund", {**too_much, "amount": "87.00", "reference": "EFT"})
    assert refunded.status_code == 200, refunded.content
    body = refunded.json()
    assert (body["remaining"], body["refunds"][0]["reference"]) == ("0.00", "EFT")
    assert body["refunds"][0]["journal"]
    assert client.get(base).json()["count"] == 0  # nothing left open
    assert client.get(base, {"status": "used"}).json()["count"] == 1
    assert client.get(url).json()["applications"][1]["amount"] == "100.00"


def test_bank_lock_date_is_a_409(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        LockDate(organisation=ctx["org"], module="bank", level="everyone", date=DAY).save()
    refused = post(ctx["client"], ctx["base"], payment(ctx, "10.00"))
    assert (refused.status_code, refused.json()["code"]) == (409, "lock.violation")
    assert ctx["client"].get(ctx["base"]).json()["count"] == 0


def test_permissions_schema_sweep_and_checks(ctx: dict[str, Any]) -> None:
    paid = post(ctx["client"], ctx["base"], payment(ctx, "50.00")).json()
    employee = User.objects.create_user("emp@refined.ca", name="Emp Loyee")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    client = Client()
    client.force_login(employee)
    assert post(client, ctx["base"], payment(ctx, "5.00")).status_code in (403, 404)
    assert client.delete(f"{ctx['base']}/{paid['id']}?reason=x").status_code in (403, 404)
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    for path in (
        "payments-received",
        "payments-received/open-invoices",
        "payments-received/{public_id}",
        "payments-received/{public_id}/allocate",
        "payments-received/{public_id}/unallocate",
        "payments-received/{public_id}/reallocate",
        "credits",
        "credits/{public_id}",
        "credits/{public_id}/invoices",
        "credits/{public_id}/apply",
        "credits/{public_id}/refund",
    ):
        assert f"/api/v1/o/{{org}}/{path}" in schema.getvalue(), path
    call_command("tenant_sweep", stdout=StringIO())
    call_command("permission_check", stdout=StringIO())
    call_command("check_feature_keys", stdout=StringIO())
