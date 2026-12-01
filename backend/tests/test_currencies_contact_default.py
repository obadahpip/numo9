"""R-01-T07 — a contact's currency is the default currency of its documents (gap-20).

Acceptance: a new invoice for a USD customer defaults to USD (and a bill for a USD supplier) when
the organisation has USD turned on; otherwise the base currency; a chosen currency must be turned
on; editing keeps the document's currency. R-02 posts foreign documents converted at their rate:
one whose date has no known rate isn't approved (``currencies.rate.missing``) — never posted
unconverted.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.currencies.defaults import document_currency
from numo9.currencies.models import OrgCurrency
from numo9.orgsettings.models import TaxRegistration
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.bill_helpers import DAY as BILL_DAY
from tests.bill_helpers import bill_books
from tests.journal_helpers import people
from tests.sales_helpers import DAY, sales_books

pytestmark = pytest.mark.django_db


def enable(org: Any, code: str) -> None:
    with org_context(org):
        OrgCurrency(organisation=org, currency=code).save()


def set_currency(contact: Any, code: str) -> None:
    with org_context(contact.organisation):
        contact.currency = code
        contact.save()


@pytest.fixture
def sales() -> dict[str, Any]:
    books = sales_books()
    who = people(books["org"])
    client = Client()
    client.force_login(who["owner"])
    with org_context(books["org"]):
        code = code_for("sales.ON.standard", "sales", DAY, books["org"])
    customer = books["customers"]["ON"]
    set_currency(customer, "USD")
    return {
        **books,
        "client": client,
        "customer": customer,
        "code": code,
        "base": f"/api/v1/o/{books['org'].public_id}/invoices",
    }


def invoice_body(ctx: dict[str, Any], **over: Any) -> dict[str, Any]:
    return {
        "customer": str(ctx["customer"].public_id),
        "date": DAY.isoformat(),
        "lines": [
            {
                "description": "Design consultation",
                "quantity": "1",
                "unit_price": "250.00",
                "account": str(ctx["revenue"].public_id),
                "tax_code": str(ctx["code"].public_id),
            }
        ],
        **over,
    }


def post(client: Client, url: str, data: Any = None) -> Any:
    return client.post(url, data or {}, content_type="application/json")


def test_helper_precedence(sales: dict[str, Any]) -> None:
    customer = sales["customer"]
    assert document_currency(customer) == "CAD"  # USD not turned on yet
    enable(sales["org"], "USD")
    assert document_currency(customer) == "USD"
    assert document_currency(customer, existing="CAD") == "CAD"
    assert document_currency(customer, "cad") == "CAD"


def test_new_invoice_for_usd_customer_defaults_usd(sales: dict[str, Any]) -> None:
    enable(sales["org"], "USD")
    made = post(sales["client"], sales["base"], invoice_body(sales))
    assert made.status_code == 201, made.content
    invoice = made.json()
    assert invoice["currency"] == "USD"
    # Editing without a currency keeps it; choosing CAD changes it.
    url = f"{sales['base']}/{invoice['id']}"
    kept = sales["client"].patch(
        url,
        {**invoice_body(sales, reference="x"), "version": invoice["version"]},
        content_type="application/json",
    )
    assert kept.status_code == 200 and kept.json()["currency"] == "USD"
    changed = sales["client"].patch(
        url,
        {**invoice_body(sales, currency="CAD"), "version": kept.json()["version"]},
        content_type="application/json",
    )
    assert changed.status_code == 200 and changed.json()["currency"] == "CAD"


def test_customer_currency_not_turned_on_falls_back_to_base(sales: dict[str, Any]) -> None:
    made = post(sales["client"], sales["base"], invoice_body(sales))
    assert made.status_code == 201 and made.json()["currency"] == "CAD"


def test_chosen_currency_must_be_turned_on(sales: dict[str, Any]) -> None:
    refused = post(sales["client"], sales["base"], invoice_body(sales, currency="EUR"))
    assert refused.status_code == 400
    assert "currency" in str(refused.json())


def test_foreign_currency_invoice_without_a_rate_is_not_approved(sales: dict[str, Any]) -> None:
    enable(sales["org"], "USD")
    invoice = post(sales["client"], sales["base"], invoice_body(sales)).json()
    refused = post(sales["client"], f"{sales['base']}/{invoice['id']}/approve")
    assert refused.status_code in (400, 409), refused.content
    assert "currencies.rate.missing" in str(refused.json())


@pytest.fixture
def purchases() -> dict[str, Any]:
    books = bill_books()
    client = Client()
    client.force_login(books["owner"])
    with org_context(books["org"]):
        tax = code_for("purchase.ON.standard", "purchase", BILL_DAY, books["org"])
        TaxRegistration(
            organisation=books["org"],
            type="rt",
            number="123456782RT0001",
            effective_from=dt.date(2020, 1, 1),
        ).save()
    set_currency(books["supplier"], "USD")
    enable(books["org"], "USD")
    return {**books, "client": client, "tax": tax}


def test_new_bill_for_usd_supplier_defaults_usd(purchases: dict[str, Any]) -> None:
    base = f"/api/v1/o/{purchases['org'].public_id}/bills"
    made = post(
        purchases["client"],
        base,
        {
            "supplier": str(purchases["supplier"].public_id),
            "date": BILL_DAY.isoformat(),
            "supplier_invoice_no": "US-1",
            "lines": [
                {
                    "description": "Tiles",
                    "quantity": "1",
                    "unit_price": "45.00",
                    "account": str(purchases["expense"].public_id),
                    "tax_code": str(purchases["tax"].public_id),
                }
            ],
        },
    )
    assert made.status_code == 201, made.content
    assert made.json()["currency"] == "USD"
    refused = post(purchases["client"], f"{base}/{made.json()['id']}/approve")
    assert "currencies.rate.missing" in str(refused.json())  # no USD rate known for its date
