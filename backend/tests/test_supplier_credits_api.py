"""E-03-T07 — supplier credits API: create a draft (lines, totals), list with status counts and
search, edit with optimistic versioning, delete drafts, preview the journal, approve, the apply
panel's open bills, apply to two bills in one request (refusals with their code), refund into a
bank account; permissions, the OpenAPI schema, the tenant sweep and the permission check."""

from __future__ import annotations

from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client

from numo9.banking.services import create_bank_account
from numo9.purchases.bill_posting import approve as approve_bill
from tests.bill_helpers import DAY, bill, bill_books, member

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = bill_books()
    client = Client()
    client.force_login(books["owner"])
    return {
        **books,
        "client": client,
        "base": f"/api/v1/o/{books['org'].public_id}/supplier-credits",
    }


def payload(books: dict[str, Any], **over: Any) -> dict[str, Any]:
    return {
        "supplier": str(books["supplier"].public_id),
        "date": DAY.isoformat(),
        "supplier_reference": "CN-77",
        "tax_mode": "no_tax",
        "lines": [
            {
                "description": "Returned tiles",
                "quantity": "2",
                "unit_price": "100.00",
                "account": str(books["expense"].public_id),
            }
        ],
        **over,
    }


def post(client: Client, url: str, data: dict[str, Any] | None = None) -> Any:
    return client.post(url, data or {}, content_type="application/json")


def posted_bill(books: dict[str, Any], price: str, number: str) -> Any:
    return approve_bill(bill(books, [("1", price)], supplier_invoice_no=number), books["owner"])


def test_crud_and_approve(books: dict[str, Any]) -> None:
    client, base = books["client"], books["base"]
    made = post(client, base, payload(books))
    assert made.status_code == 201, made.content
    credit = made.json()
    assert (credit["status"], credit["total"], credit["remaining"]) == ("draft", "200.00", "200.00")
    url = f"{base}/{credit['id']}"
    edited = client.patch(
        url,
        {**payload(books, supplier_reference="CN-78"), "version": credit["version"]},
        content_type="application/json",
    )
    assert edited.status_code == 200 and edited.json()["supplier_reference"] == "CN-78"
    stale = client.patch(
        url, {**payload(books), "version": credit["version"]}, content_type="application/json"
    )
    assert (stale.status_code, stale.json()["code"]) == (409, "purchases.supplier_credit.stale")
    listed = client.get(base, {"q": "CN-78"}).json()
    assert [r["id"] for r in listed["results"]] == [credit["id"]]
    assert listed["counts"]["draft"] == 1
    preview = client.get(f"{url}/preview").json()
    assert preview["journal"]["complete"] is True
    assert sum(float(x["debit"]) for x in preview["journal"]["lines"]) == 200.0
    approved = post(client, f"{url}/approve")
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    assert approved.json()["journal"]
    again = post(client, f"{url}/approve")
    assert (again.status_code, again.json()["code"]) == (
        400,
        "purchases.supplier_credit.not_draft",
    )
    assert client.delete(url).json()["code"] == "purchases.supplier_credit.not_deletable"
    draft = post(client, base, payload(books)).json()
    assert client.delete(f"{base}/{draft['id']}").status_code == 204
    assert client.get(f"{base}/{draft['id']}").status_code == 404
    wrong = post(
        client,
        base,
        payload(
            books,
            bill=str(posted_bill(books, "10", "W-1").public_id),
            supplier=str(books["other"].public_id),
        ),
    )
    assert wrong.status_code == 400 and "bill" in wrong.json()


def test_apply_to_two_bills_and_refund(books: dict[str, Any]) -> None:
    client, base = books["client"], books["base"]
    first = posted_bill(books, "120.00", "P-1")
    second = posted_bill(books, "150.00", "P-2")
    credit = post(client, base, payload(books)).json()
    url = f"{base}/{credit['id']}"
    post(client, f"{url}/approve")
    panel = client.get(f"{url}/bills").json()
    assert panel["remaining"] == "200.00"
    assert [b["id"] for b in panel["results"]] == [str(first.public_id), str(second.public_id)]
    over = post(
        client,
        f"{url}/apply",
        {"applications": [{"bill": str(first.public_id), "amount": "130.00"}]},
    )
    assert (over.status_code, over.json()["code"]) == (400, "purchases.supplier_credit.over_bill")
    done = post(
        client,
        f"{url}/apply",
        {
            "applications": [
                {"bill": str(first.public_id), "amount": "120.00"},
                {"bill": str(second.public_id), "amount": "50.00"},
            ]
        },
    )
    assert done.status_code == 200, done.content
    body = done.json()
    assert (body["status"], body["remaining"], len(body["applications"])) == (
        "partially_applied",
        "30.00",
        2,
    )
    bills = f"/api/v1/o/{books['org'].public_id}/bills"
    assert client.get(f"{bills}/{first.public_id}").json()["status"] == "paid"
    shown = client.get(f"{bills}/{second.public_id}").json()
    assert (shown["status"], shown["amount_due"]) == ("partially_paid", "100.00")
    bank = create_bank_account(books["org"], type="chequing", display_name="RBC Chequing")
    refund = {"bank_account": str(bank.public_id), "date": DAY.isoformat(), "amount": "30.01"}
    refused = post(client, f"{url}/refund", refund)
    assert refused.json()["code"] == "purchases.supplier_credit.over_refund"
    refunded = post(client, f"{url}/refund", {**refund, "amount": "30.00", "reference": "EFT"})
    assert refunded.status_code == 200, refunded.content
    assert refunded.json()["status"] == "applied"
    assert refunded.json()["refunds"][0]["reference"] == "EFT"


def test_permissions_schema_and_sweep(books: dict[str, Any]) -> None:
    credit = post(books["client"], books["base"], payload(books)).json()
    employee = member(books["org"], "emp@refined.ca", "employee")
    client = Client()
    client.force_login(employee)
    assert post(client, f"{books['base']}/{credit['id']}/approve").status_code in (403, 404)
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    for path in (
        "supplier-credits",
        "supplier-credits/{public_id}/approve",
        "supplier-credits/{public_id}/apply",
        "supplier-credits/{public_id}/refund",
        "supplier-credits/{public_id}/bills",
    ):
        assert f"/api/v1/o/{{org}}/{path}" in schema.getvalue(), path
    call_command("tenant_sweep", stdout=StringIO())
    call_command("permission_check", stdout=StringIO())
