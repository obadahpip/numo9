"""D-06-T08 — the credit notes API: create a draft (server figures), list with status counts and
search, edit with the version check (409), delete a draft only, preview the journal (Dr revenue,
Dr HST, Cr AR) and the period ribbon, approve (numbered CN-…), "Credit this invoice" from the
current revision, the apply panel's open invoices, apply to two invoices in one request
(over-application refused, nothing applied), refund to a bank, the PDF; an employee can't approve;
gap-14 — a package without credit notes answers the explicit 402 in place on every route, never a
redirect; the routes are in the OpenAPI schema; the tenant sweep and permission check pass."""

from __future__ import annotations

from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client

from numo9.accounts.models import User
from numo9.banking.services import create_bank_account
from numo9.sales.posting import approve as approve_invoice
from numo9.sales.receipts import receive_payment
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.credit_note_helpers import credit_note
from tests.entitlement_helpers import package, payroll_keys, subscribe
from tests.journal_helpers import people
from tests.sales_helpers import DAY, draft, sales_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = sales_books()
    who = people(books["org"])
    owner = Client()
    owner.force_login(who["owner"])
    with org_context(books["org"]):
        code = code_for("sales.ON.standard", "sales", DAY, books["org"])
    base = f"/api/v1/o/{books['org'].public_id}/credit-notes"
    return {**books, **who, "client": owner, "base": base, "code": code}


def body(ctx: dict[str, Any], **over: Any) -> dict[str, Any]:
    return {
        "customer": str(ctx["customers"]["ON"].public_id),
        "date": DAY.isoformat(),
        "reference": "RMA-12",
        "lines": [
            {
                "description": "Returned chairs",
                "quantity": "2",
                "unit_price": "100.00",
                "account": str(ctx["revenue"].public_id),
                "tax_code": str(ctx["code"].public_id),
            }
        ],
        **over,
    }


def post(client: Client, url: str, data: dict[str, Any] | None = None) -> Any:
    return client.post(url, data or {}, content_type="application/json")


def invoice(ctx: dict[str, Any], price: str) -> Any:
    return approve_invoice(draft(ctx, [("1", price, "sales.ON.standard")]), ctx["owner"])


def test_create_edit_list_preview_approve_delete(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    made = post(client, base, body(ctx))
    assert made.status_code == 201, made.content
    note = made.json()
    assert (note["status"], note["number"], note["total"], note["tax_total"]) == (
        "draft",
        "",
        "226.00",
        "26.00",
    )
    url = f"{base}/{note['id']}"
    edited = client.patch(
        url,
        {**body(ctx, reference="RMA-13"), "version": note["version"]},
        content_type="application/json",
    )
    assert edited.status_code == 200 and edited.json()["reference"] == "RMA-13"
    stale = client.patch(
        url, {**body(ctx), "version": note["version"]}, content_type="application/json"
    )
    assert (stale.status_code, stale.json()["code"]) == (409, "sales.credit_note.stale")
    listed = client.get(base, {"q": "RMA-13"}).json()
    assert [r["id"] for r in listed["results"]] == [note["id"]]
    assert listed["counts"]["draft"] == 1 and listed["count"] == 1
    preview = client.get(f"{url}/preview").json()
    lines = preview["journal"]["lines"]
    assert preview["journal"]["complete"] is True and preview["period"]["date"] == DAY.isoformat()
    assert sum(float(x["debit"]) for x in lines) == 226.0  # Dr revenue 200 + Dr HST 26
    assert sum(float(x["credit"]) for x in lines) == 226.0  # Cr AR
    approved = post(client, f"{url}/approve")
    assert approved.status_code == 200, approved.content
    shown = approved.json()
    assert shown["status"] == "approved" and shown["number"].startswith("CN-")
    assert shown["journal"] and shown["remaining"] == "226.00"
    assert client.get(f"{url}/preview").json()["journal"]["posted"] is True
    again = post(client, f"{url}/approve")
    assert (again.status_code, again.json()["code"]) == (400, "sales.credit_note.not_draft")
    assert client.patch(url, body(ctx), content_type="application/json").status_code == 400
    assert client.delete(url).json()["code"] == "sales.credit_note.not_deletable"
    other = post(client, base, body(ctx)).json()
    assert client.delete(f"{base}/{other['id']}").status_code == 204
    assert client.get(f"{base}/{other['id']}").status_code == 404
    pdf = client.get(f"{url}/pdf")
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    assert shown["number"] in pdf["Content-Disposition"]


def test_credit_this_invoice_copies_the_current_revision(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    credited = invoice(ctx, "300.00")
    made = post(client, f"{base}/from-invoice", {"invoice": str(credited.public_id)})
    assert made.status_code == 201, made.content
    note = made.json()
    assert note["invoice"]["id"] == str(credited.public_id)
    assert (note["status"], note["total"]) == ("draft", "339.00")
    assert [line["unit_price"] for line in note["lines"]] == ["300.0000"]
    listed = client.get(base, {"invoice": str(credited.public_id)}).json()
    assert [r["id"] for r in listed["results"]] == [note["id"]]
    unposted = draft(ctx, [("1", "10.00", "sales.ON.standard")])
    refused = post(client, f"{base}/from-invoice", {"invoice": str(unposted.public_id)})
    assert (refused.status_code, refused.json()["code"]) == (
        400,
        "sales.credit_note.invoice_not_posted",
    )
    wrong = post(
        client,
        base,
        body(ctx, invoice=str(credited.public_id), customer=str(ctx["customers"]["BC"].public_id)),
    )
    assert wrong.status_code == 400 and "invoice" in wrong.json()


def test_apply_to_two_invoices_in_one_flow_and_refund(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    first, second = invoice(ctx, "100.00"), invoice(ctx, "200.00")  # 113.00, 226.00
    note = post(client, base, body(ctx)).json()  # 226.00
    url = f"{base}/{note['id']}"
    early = client.get(f"{url}/invoices").json()
    assert early["usable"] is False
    post(client, f"{url}/approve")
    panel = client.get(f"{url}/invoices").json()
    assert panel["remaining"] == "226.00" and panel["usable"] is True
    rows = {r["id"]: r for r in panel["results"]}
    assert rows[str(first.public_id)]["amount_due"] == "113.00"
    assert rows[str(second.public_id)]["amount_due"] == "226.00"
    over = post(
        client,
        f"{url}/apply",
        {"applications": [{"invoice": str(first.public_id), "amount": "113.01"}]},
    )
    assert (over.status_code, over.json()["code"]) == (400, "sales.credit_note.over_invoice")
    too_much = post(
        client,
        f"{url}/apply",
        {
            "applications": [
                {"invoice": str(first.public_id), "amount": "113.00"},
                {"invoice": str(second.public_id), "amount": "113.01"},
            ]
        },
    )
    assert too_much.json()["code"] == "sales.credit_note.over_credit"
    assert client.get(url).json()["applications"] == []  # all or nothing
    done = post(
        client,
        f"{url}/apply",
        {
            "applications": [
                {"invoice": str(first.public_id), "amount": "113.00"},
                {"invoice": str(second.public_id), "amount": "100.00"},
            ]
        },
    )
    assert done.status_code == 200, done.content
    shown = done.json()
    assert (shown["status"], shown["remaining"], len(shown["applications"])) == (
        "partially_applied",
        "13.00",
        2,
    )
    invoices = f"/api/v1/o/{ctx['org'].public_id}/invoices"
    assert client.get(f"{invoices}/{first.public_id}").json()["status"] == "paid"
    left = client.get(f"{url}/invoices").json()
    assert [(r["id"], r["amount_due"]) for r in left["results"]] == [
        (str(second.public_id), "126.00")
    ]
    bank = create_bank_account(ctx["org"], type="chequing", display_name="TD Chequing")
    # money in the bank (F-07: a refund cannot overdraw it without a reason)
    receive_payment(ctx["customers"]["BC"], bank, DAY, Decimal("1000"), ctx["owner"])
    refund = {"bank_account": str(bank.public_id), "date": DAY.isoformat(), "amount": "13.01"}
    refused = post(client, f"{url}/refund", refund)
    assert refused.json()["code"] == "sales.credit_note.over_refund"
    refunded = post(client, f"{url}/refund", {**refund, "amount": "13.00", "reference": "Chq 7"})
    assert refunded.status_code == 200, refunded.content
    assert refunded.json()["status"] == "applied"
    assert refunded.json()["refunds"][0]["reference"] == "Chq 7"
    assert refunded.json()["refunds"][0]["journal"]


def test_an_employee_cannot_approve_or_refund(ctx: dict[str, Any]) -> None:
    note = post(ctx["client"], ctx["base"], body(ctx)).json()
    employee = User.objects.create_user("emp@refined.ca", name="Emp")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    client = Client()
    client.force_login(employee)
    url = f"{ctx['base']}/{note['id']}"
    assert post(client, f"{url}/approve").status_code == 403
    assert post(client, f"{url}/refund", {}).status_code == 403


@pytest.mark.gap("gap-14")
def test_gated_credit_notes_answer_402_in_place_never_a_redirect(ctx: dict[str, Any]) -> None:
    """Xero silently redirects the credit note page; Numo9 answers the explicit 402 on the very
    URL asked for — the feature, its product and the packages that include it."""
    client, base = ctx["client"], ctx["base"]
    note = credit_note(ctx, [("1", "50.00", "sales.ON.standard")])  # before the gate is cached
    payroll_keys()
    package("complete", ["accounting", "payroll"], "Complete")
    subscribe(ctx["org"], package("payroll_only", ["payroll"], "Payroll only"))
    url = f"{base}/{note.public_id}"
    calls = [
        ("get", base, "accounting.credit_notes.read"),
        ("post", base, "accounting.credit_notes.write"),
        ("post", f"{base}/from-invoice", "accounting.credit_notes.write"),
        ("get", url, "accounting.credit_notes.read"),
        ("patch", url, "accounting.credit_notes.write"),
        ("delete", url, "accounting.credit_notes.write"),
        ("get", f"{url}/preview", "accounting.credit_notes.read"),
        ("post", f"{url}/approve", "accounting.credit_notes.write"),
        ("get", f"{url}/invoices", "accounting.credit_notes.read"),
        ("post", f"{url}/apply", "accounting.credit_notes.write"),
        ("post", f"{url}/refund", "accounting.credit_notes.write"),
        ("get", f"{url}/pdf", "accounting.credit_notes.read"),
    ]
    for method, path, key in calls:
        response = getattr(client, method)(path, {}, content_type="application/json")
        assert response.status_code == 402, (method, path, response.status_code)
        assert not response.has_header("Location"), (method, path)
        payload = response.json()
        assert payload["code"] == "entitlement.feature_not_in_package"
        assert (payload["feature"], payload["product"]) == (key, "accounting")
        assert {"code": "complete", "name": "Complete"} in payload["packages"]
        assert payload["detail"]


def test_schema_sweep_and_permission_check(ctx: dict[str, Any]) -> None:
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    for path in (
        "credit-notes",
        "credit-notes/from-invoice",
        "credit-notes/{public_id}",
        "credit-notes/{public_id}/preview",
        "credit-notes/{public_id}/approve",
        "credit-notes/{public_id}/invoices",
        "credit-notes/{public_id}/apply",
        "credit-notes/{public_id}/refund",
        "credit-notes/{public_id}/pdf",
    ):
        assert f"/api/v1/o/{{org}}/{path}" in schema.getvalue(), path
    call_command("tenant_sweep", stdout=StringIO())
    call_command("permission_check", stdout=StringIO())
