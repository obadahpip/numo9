"""R-02-T03 — foreign invoice and bill posting: AR/AP in CAD at the document rate, the foreign
amount tracked on every line.

Fixtures (Bank of Canada USD rate 1.3684 on 15 June 2026):

- invoice USD 1,000.00 + HST 13 % = USD 1,130.00 → Dr AR 1,546.29 (USD 1,130.00) / Cr Sales
  1,368.40 (USD −1,000.00) / Cr HST payable 177.89 (USD −130.00); the HST tax line is 177.89 on
  a basis of 1,368.40 (GST at the rate of the day the tax is payable);
- three lines of USD 10.01 at a typed rate 1.3333 → AR 40.04 = 30.03 × 1.3333, Sales 3 × 13.35,
  Dr Rounding 0.01 (R-02-T02 line-sum reconciliation);
- bill USD 500.00 + HST → Dr expense 684.20 / Dr ITC 88.95 / Cr AP 773.15 (USD −565.00);
- a USD bill with a 10 % holdback keeps the holdback's USD amount;
- a USD credit note posts the mirror of an invoice;
- a CAD invoice keeps lines without a currency; the rate is stored on the document at approval.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.ledger.models import JournalLine
from numo9.ledger.trial_balance import trial_balance
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.sales.posting import approve
from numo9.tax.models import TaxLine
from numo9.tenancy.context import org_context
from tests.bill_helpers import DAY as BILL_DAY
from tests.bill_helpers import bill, bill_books
from tests.credit_note_helpers import credit_note
from tests.fx_helpers import DAY, D, enable, fx_books, ledger_lines, rate
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
HST = "sales.ON.standard"


@pytest.fixture
def books() -> dict[str, Any]:
    books = fx_books()
    rate(DAY, "1.3684")
    return books


def test_usd_invoice_posts_ar_in_cad_at_the_document_rate(books: dict[str, Any]) -> None:
    org = books["org"]
    invoice = approve(draft(books, [("1", "1000.00", HST)], currency="USD"), books["owner"])
    with org_context(org):
        invoice.refresh_from_db()
    assert invoice.exchange_rate == D("1.3684")
    assert (invoice.currency, invoice.total) == ("USD", D("1130.00"))  # the document's figures
    assert ledger_lines(invoice.journal_entry, org) == [
        ("4000", D("0"), D("1368.40"), "USD", D("-1000.00")),
        ("2100", D("0"), D("177.89"), "USD", D("-130.00")),
        ("1100", D("1546.29"), D("0"), "USD", D("1130.00")),
    ]
    with org_context(org):
        assert trial_balance("accounting").balanced
        (tax,) = TaxLine.objects.filter(entry=invoice.journal_entry)
        assert (tax.basis, tax.tax) == (D("1368.40"), D("177.89"))


def test_line_sum_difference_goes_to_rounding(books: dict[str, Any]) -> None:
    org = books["org"]
    made = draft(
        books,
        [("1", "10.01", ""), ("1", "10.01", ""), ("1", "10.01", "")],
        currency="USD",
        exchange_rate=D("1.3333"),
        tax_mode="no_tax",
    )
    invoice = approve(made, books["owner"])
    lines = ledger_lines(invoice.journal_entry, org)
    assert lines[:3] == [("4000", D("0"), D("13.35"), "USD", D("-10.01"))] * 3
    assert lines[3] == ("1100", D("40.04"), D("0"), "USD", D("30.03"))
    assert lines[4] == ("6900", D("0.01"), D("0"), None, None)  # credits 40.05 > AR 40.04
    with org_context(org):
        invoice.refresh_from_db()
    assert invoice.exchange_rate == D("1.3333")  # a typed rate is kept


def test_cad_invoice_has_no_foreign_amounts(books: dict[str, Any]) -> None:
    invoice = approve(draft(books, [("1", "100.00", HST)], currency="CAD"), books["owner"])
    assert all(line[3] is None for line in ledger_lines(invoice.journal_entry, books["org"]))
    with org_context(books["org"]):
        invoice.refresh_from_db()
    assert invoice.exchange_rate == D("1")


def test_usd_credit_note_mirrors_an_invoice(books: dict[str, Any]) -> None:
    from numo9.sales.credit_notes import approve as approve_note

    note = approve_note(
        credit_note(books, [("1", "100.00", HST)], currency="USD", contact=books["customer"]),
        books["owner"],
    )
    assert ledger_lines(note.journal_entry, books["org"]) == [
        ("4000", D("136.84"), D("0"), "USD", D("100.00")),
        ("2100", D("17.79"), D("0"), "USD", D("13.00")),
        ("1100", D("0"), D("154.63"), "USD", D("-113.00")),
    ]


def test_rate_is_resolved_on_save_and_can_be_typed_through_the_api(books: dict[str, Any]) -> None:
    from numo9.tax.resolver import code_for

    client = Client()
    client.force_login(books["owner"])
    org = books["org"]
    with org_context(org):
        code = code_for(HST, "sales", DAY, org)
    body = {
        "customer": str(books["customer"].public_id),
        "date": DAY.isoformat(),
        "lines": [
            {
                "description": "Consulting",
                "quantity": "1",
                "unit_price": "100.00",
                "account": str(books["revenue"].public_id),
                "tax_code": str(code.public_id),
            }
        ],
    }
    base = f"/api/v1/o/{org.public_id}/invoices"
    made = client.post(base, body, content_type="application/json")
    assert made.status_code == 201, made.content
    assert (made.json()["currency"], D(made.json()["exchange_rate"])) == ("USD", D("1.3684"))
    typed = client.patch(
        f"{base}/{made.json()['id']}",
        {**body, "exchange_rate": "1.35", "version": made.json()["version"]},
        content_type="application/json",
    )
    assert typed.status_code == 200, typed.content
    assert D(typed.json()["exchange_rate"]) == D("1.35")
    kept = client.patch(
        f"{base}/{made.json()['id']}",
        {**body, "reference": "PO 7", "version": typed.json()["version"]},
        content_type="application/json",
    )
    assert D(kept.json()["exchange_rate"]) == D("1.35")  # editing keeps a typed rate
    approved = client.post(f"{base}/{made.json()['id']}/approve", content_type="application/json")
    assert approved.status_code == 200, approved.content
    with org_context(org):
        ar = JournalLine.objects.get(account__system_role="ar", contact=books["customer"])
    assert (ar.debit, ar.foreign_amount, ar.exchange_rate) == (D("152.55"), D("113.00"), D("1.35"))


@pytest.fixture
def purchases() -> dict[str, Any]:
    books = bill_books()
    enable(books["org"])
    rate(BILL_DAY, "1.3684")
    from numo9.orgsettings.models import TaxRegistration

    with org_context(books["org"]):
        TaxRegistration(
            organisation=books["org"],
            type="rt",
            number="123456782RT0001",
            effective_from=BILL_DAY.replace(year=2020),
        ).save()
    return books


def test_usd_bill_posts_ap_in_cad(purchases: dict[str, Any]) -> None:
    org = purchases["org"]
    made = bill(
        purchases,
        [("1", "500.00")],
        tax="purchase.ON.standard",
        currency="USD",
        supplier_invoice_no="U1",
    )
    posted = approve_bill(made, purchases["owner"])
    lines = ledger_lines(posted.journal_entry, org)
    assert [
        (debit, credit, currency, foreign) for _code, debit, credit, currency, foreign in lines
    ] == [
        (D("684.20"), D("0"), "USD", D("500.00")),
        (D("88.95"), D("0"), "USD", D("65.00")),
        (D("0"), D("773.15"), "USD", D("-565.00")),
    ]
    with org_context(org):
        assert trial_balance("accounting").balanced


def test_usd_bill_holdback_keeps_its_usd_amount(purchases: dict[str, Any]) -> None:
    made = bill(
        purchases,
        [("1", "1000.00")],
        currency="USD",
        supplier_invoice_no="U2",
        holdback_type="percent",
        holdback_value=Decimal("10"),
    )
    posted = approve_bill(made, purchases["owner"])
    lines = ledger_lines(posted.journal_entry, purchases["org"])
    assert lines[1][1:] == (D("0"), D("1231.56"), "USD", D("-900.00"))  # AP 1,368.40 − 136.84
    assert lines[2][1:] == (D("0"), D("136.84"), "USD", D("-100.00"))  # Holdbacks payable
