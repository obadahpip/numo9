"""FN-04-T12 — credit-terms interest APIs (feature finance.credit_terms).

FN-04-T11 exposed ``credit-terms/accounts`` only; T12 adds, under ``/api/v1/o/<org>/finance/``:
the interest run preview and commit, interest charged, discount analytics, the screen export,
a bill's cost of forgoing, an invoice's accrued interest, and supplier interest (list, from a
statement line, accrual preview and accrue). Acceptance: OpenAPI, tenant sweep (in
``test_finance_loans_api``), 402 without the Finance product. Also 403 for an employee on the
writes, 409 for refusals (stale total, line recorded twice), 400 for bad parameters, another
organisation's bill 404.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.contacts.models import PaymentTerm
from numo9.contacts.supplier_statements import add_line, create_manual_statement
from numo9.purchases import bill_payments
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.sales.models import Invoice
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.bill_helpers import DAY, bill
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people
from tests.payment_helpers import fund, payment_books
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db
D = Decimal
DUE = dt.date(2026, 10, 16)
AS_AT = dt.date(2026, 11, 30)


def base(org: Any) -> str:
    return f"/api/v1/o/{org.public_id}/finance/"


def client_for(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def sales() -> dict[str, Any]:
    books = sales_books()
    books.update(people(books["org"]))
    org = books["org"]
    with org_context(org):
        term = PaymentTerm.objects.create(
            organisation=org,
            name_i18n={"en-ca": "Net 30, 1.5 % a month"},
            days=30,
            late_interest_pct=D("1.5"),
            late_interest_period="month",
            late_interest_grace_days=15,
            late_interest_minimum=D("5.00"),
        )

    def invoice(price: str, due: dt.date, province: str = "ON") -> Invoice:
        made = draft(books, [("1", price, "")], province=province)
        with org_context(org):
            made.due_date = due
            made.terms = term
            made.save(update_fields=["due_date", "terms"])
        return approve(made, books["owner"])

    books["on_1"] = invoice("1000.00", DUE)  # 22.19
    books["on_2"] = invoice("80.00", dt.date(2026, 11, 13))  # minimum 5.00
    books["bc"] = invoice("2000.00", DUE, province="BC")  # 44.38
    books["recent"] = invoice("450.00", dt.date(2026, 11, 22))  # within grace
    books["client"] = client_for(books["owner"])
    books["url"] = base(org)
    return books


@pytest.fixture
def purchases() -> dict[str, Any]:
    books = payment_books()
    fund(books)
    with org_context(books["org"]):
        term = PaymentTerm.objects.get(code="2_10_net_30")
        term.late_interest_pct = D("1.5")
        term.late_interest_period = "month"
        term.save()
        books["term"] = term
    books["client"] = client_for(books["owner"])
    books["url"] = base(books["org"])
    return books


def post(client: Client, url: str, body: dict[str, Any]) -> Any:
    return client.post(url, body, content_type="application/json")


def test_interest_run_preview_commit_and_charged(sales: dict[str, Any]) -> None:
    client, url = sales["client"], sales["url"]
    shown = client.get(f"{url}terms-interest/runs/preview", {"as_at": AS_AT.isoformat()})
    assert shown.status_code == 200, shown.content
    data = shown.json()
    assert data["total"] == "71.57" and data["tax_code"] == "sales.exempt"
    assert data["account"]["code"] == "4500"
    totals = {c["contact"]["name"]: (c["total"], len(c["lines"])) for c in data["charges"]}
    assert totals == {"BC Customer Ltd": ("44.38", 1), "ON Customer Ltd": ("27.19", 2)}
    lines = {li["invoice"]["number"]: li for c in data["charges"] for li in c["lines"]}
    first = lines[sales["on_1"].number]
    assert first["calculation"]["days"] == 45 and first["calculation"]["balance"] == "1000.00"
    assert first["terms"]["period"] == "month" and first["terms"]["rate_pct"] == "1.5"
    assert lines[sales["on_2"].number]["calculation"]["minimum_applied"] is True
    assert [s["skipped"] for s in data["skipped"]] == ["within_grace"]

    accrued = client.get(
        f"{url}invoices/{sales['on_1'].public_id}/interest-accrued", {"as_at": AS_AT.isoformat()}
    ).json()
    assert (accrued["overdue"], accrued["accrued"], accrued["currency"]) == (True, "22.19", "CAD")
    recent = client.get(
        f"{url}invoices/{sales['recent'].public_id}/interest-accrued", {"as_at": AS_AT.isoformat()}
    ).json()
    assert (recent["accrued"], recent["skipped"]) == ("0.00", "within_grace")

    stale = post(
        client, f"{url}terms-interest/runs", {"as_at": AS_AT.isoformat(), "expected_total": "70.00"}
    )
    assert stale.status_code == 409 and stale.json()["code"] == "finance.interest_run.stale"
    made = post(
        client, f"{url}terms-interest/runs", {"as_at": AS_AT.isoformat(), "expected_total": "71.57"}
    )
    assert made.status_code == 201, made.content
    body = made.json()
    assert body["total"] == "71.57" and len(body["invoices"]) == 2
    assert {i["status"] for i in body["invoices"]} == {"approved"}

    charged = client.get(
        f"{url}terms-interest/charged", {"date_from": "2026-11-01", "date_to": "2026-11-30"}
    ).json()
    assert (charged["total"], charged["documents"], charged["items"]) == ("71.57", 2, 3)
    assert charged["tieout"]["gl"] == "71.57" and charged["tieout"]["difference"] == "0.00"
    after = client.get(
        f"{url}invoices/{sales['on_1'].public_id}/interest-accrued", {"as_at": AS_AT.isoformat()}
    ).json()
    assert after["accrued"] == "0.00"  # charged up to the run date


def test_bad_parameters_are_400(sales: dict[str, Any]) -> None:
    client, url = sales["client"], sales["url"]
    assert client.get(f"{url}terms-interest/runs/preview", {"as_at": "30/11"}).status_code == 400
    assert client.get(f"{url}terms-interest/runs/preview", {"contact": "x"}).status_code == 400
    assert client.get(f"{url}discounts/analytics", {"side": "both"}).status_code == 400
    assert (
        client.get(
            f"{url}discounts/analytics", {"date_from": "2026-07-01", "date_to": "2026-06-01"}
        ).status_code
        == 400
    )
    assert client.get(f"{url}credit-terms/export", {"tab": "x"}).status_code == 400
    assert post(client, f"{url}terms-interest/runs", {}).status_code == 400


def test_discounts_analytics_export_and_cost_of_forgoing(purchases: dict[str, Any]) -> None:
    client, url = purchases["client"], purchases["url"]
    paid = approve_bill(
        bill(
            purchases,
            [("1", "1000.00")],
            tax="purchase.ON.standard",
            supplier_invoice_no="NL-1",
            terms=purchases["term"],
        ),
        purchases["owner"],
    )
    bill_payments.pay_bill(paid, purchases["bank"], DAY + dt.timedelta(days=5), D("1107.40"))
    period = {"date_from": "2026-06-01", "date_to": "2026-06-30"}
    found = client.get(f"{url}discounts/analytics", {**period, "side": "purchase"}).json()
    assert (found["captured"], found["captured_count"], found["share"]) == ("22.60", 1, "100.0")
    assert found["tieout"]["difference"] == "0.00"
    monthly = client.get(f"{url}discounts/analytics", {**period, "group_by": "month"}).json()
    assert [g["key"] for g in monthly["groups"]] == ["2026-06"]

    csv = client.get(f"{url}credit-terms/export", {**period, "tab": "captured", "export": "csv"})
    assert csv.status_code == 200 and csv["Content-Type"].startswith("text/csv")
    text = csv.content.decode("utf-8-sig")
    assert "Contact,Captured (count),Captured" in text and "Total,1,22.60,0,0.00,100.0" in text
    xlsx = client.get(f"{url}credit-terms/export", {**period, "tab": "received", "export": "xlsx"})
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"

    open_bill = approve_bill(
        bill(
            purchases,
            [("1", "1000.00")],
            tax="purchase.ON.standard",
            supplier_invoice_no="NL-2",
            terms=purchases["term"],
            date=dt.date.today(),
        ),
        purchases["owner"],
    )
    banner = client.get(f"{url}bills/{open_bill.public_id}/cost-of-forgoing").json()
    assert banner["state"] == "open"
    assert (banner["pay_now"], banner["discount"], banner["pay_later"]) == (
        "1107.40",
        "22.60",
        "1130.00",
    )
    assert banner["annual_cost_pct"] == "37.24" and banner["formula"]["is_default"]
    assert banner["bill"]["id"] == str(open_bill.public_id)
    captured = client.get(f"{url}bills/{paid.public_id}/cost-of-forgoing").json()
    assert (captured["state"], captured["discount"]) == ("captured", "22.60")

    other = Organisation.objects.create(name="Northern Lights Ltd.")
    OrganisationMember.objects.create(organisation=other, user=purchases["owner"], role="owner")
    assert client.get(f"{base(other)}bills/{paid.public_id}/cost-of-forgoing").status_code == 404


def test_supplier_interest_endpoints(purchases: dict[str, Any]) -> None:
    client, url, org = purchases["client"], purchases["url"], purchases["org"]
    overdue = approve_bill(
        bill(purchases, [("1", "1000.00")], supplier_invoice_no="CS-9", terms=purchases["term"]),
        purchases["owner"],
    )
    as_at = (DAY + dt.timedelta(days=60)).isoformat()  # due DAY + 30: 30 days overdue
    assert overdue.due_date == DAY + dt.timedelta(days=30)
    shown = client.get(f"{url}supplier-interest/accrual/preview", {"as_at": as_at}).json()
    assert shown["total"] == "14.79"  # 1,000.00 × 18 % × 30 / 365
    assert shown["charges"][0]["lines"][0]["calculation"]["days"] == 30
    stale = post(
        client, f"{url}supplier-interest/accrual", {"as_at": as_at, "expected_total": "1.00"}
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "finance.supplier_interest.stale"
    accrued = post(
        client,
        f"{url}supplier-interest/accrual",
        {"as_at": as_at, "expected_total": "14.79", "non_deductible": True},
    )
    assert accrued.status_code == 201, accrued.content
    assert accrued.json()["total"] == "14.79"
    assert accrued.json()["records"][0]["non_deductible"] is True

    with org_context(org):
        statement = create_manual_statement(purchases["supplier"], dt.date(2026, 11, 30))
        line = add_line(statement, dt.date(2026, 11, 20), D("36.00"), reference="INT-11")
    made = post(client, f"{url}supplier-interest/from-statement", {"line": str(line.public_id)})
    assert made.status_code == 201, made.content
    record = made.json()
    assert (record["source"], record["amount"], record["non_deductible"]) == (
        "statement",
        "36.00",
        False,
    )
    again = post(client, f"{url}supplier-interest/from-statement", {"line": str(line.public_id)})
    assert again.status_code == 409
    assert again.json()["code"] == "finance.supplier_interest.recorded"

    listed = client.get(
        f"{url}supplier-interest", {"date_from": "2026-06-01", "date_to": "2026-12-31"}
    ).json()
    assert listed["total"] == "50.79" and listed["non_deductible"] == "14.79"
    assert {r["source"] for r in listed["records"]} == {"statement", "accrual"}
    assert listed["tieout"]["difference"] == "0.00"


ENDPOINTS: list[tuple[str, str]] = [
    ("get", "terms-interest/runs/preview"),
    ("post", "terms-interest/runs"),
    ("get", "terms-interest/charged"),
    ("get", "discounts/analytics"),
    ("get", "credit-terms/export"),
    ("get", "supplier-interest"),
    ("post", "supplier-interest/from-statement"),
    ("get", "supplier-interest/accrual/preview"),
    ("post", "supplier-interest/accrual"),
]


def test_402_without_the_finance_product(sales: dict[str, Any]) -> None:
    package("finance", ["accounting", "finance"], "Finance plus")
    subscribe(sales["org"], package("starter", ["accounting", "tax"], "Starter"))
    client, url = sales["client"], sales["url"]
    paths = [
        *ENDPOINTS,
        ("get", f"invoices/{sales['on_1'].public_id}/interest-accrued"),
        ("get", f"bills/{sales['on_1'].public_id}/cost-of-forgoing"),
    ]
    for verb, path in paths:
        response = post(client, url + path, {}) if verb == "post" else client.get(url + path)
        assert response.status_code == 402, (path, response.content)
        assert response.json()["product"] == "finance"


def test_employee_cannot_write(sales: dict[str, Any]) -> None:
    clerk = User.objects.create_user("lee@maple.ca", name="Lee")
    OrganisationMember.objects.create(organisation=sales["org"], user=clerk, role="employee")
    client = client_for(clerk)
    for verb, path in ENDPOINTS:
        response = (
            post(client, sales["url"] + path, {})
            if verb == "post"
            else client.get(sales["url"] + path)
        )
        assert response.status_code == 403, path


def test_in_openapi_schema(sales: dict[str, Any]) -> None:
    paths = sales["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for _verb, path in ENDPOINTS:
        assert f"/api/v1/o/{{org}}/finance/{path}" in paths, path
    assert "/api/v1/o/{org}/finance/bills/{public_id}/cost-of-forgoing" in paths
    assert "/api/v1/o/{org}/finance/invoices/{public_id}/interest-accrued" in paths
