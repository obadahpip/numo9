"""R-02-T05 — cross-currency payment: a USD document settled from a CAD bank account.

Acceptance: the exchange clearing account nets to 0 (CAD and USD) after the payment. Fixtures
(invoice USD 1,130.00 on AR at 1,546.29; Bank of Canada 1.3500 on 15 Jul):

- the customer's USD 1,130.00 arrives as CAD 1,520.00 in the CAD chequing account: Dr bank
  1,520.00 / Cr + Dr USD exchange clearing 1,520.00 (USD ∓1,130.00) / Cr AR 1,546.29 (USD
  −1,130.00) / Dr FX loss 26.29 — the payment's rate is what the bank gave (1.3451327434);
- without the CAD amount the rate of the day is used (1,525.50, loss 20.79);
- a USD bill (AP 773.15) paid with CAD 770.00 from the CAD account: gain 3.15, clearing 0;
- a USD payment into a EUR account is refused; so is a CAD bill from a USD account.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.banking.fx import clearing_account
from numo9.banking.services import create_bank_account
from numo9.ledger.trial_balance import trial_balance
from numo9.purchases.bill_payments import PaymentRefused, pay_bill
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.sales.posting import approve
from numo9.sales.receipts import ReceiptRefused, receive_payment
from numo9.tenancy.context import org_context
from tests.fx_helpers import DAY, D, enable, fx_books, ledger_lines, rate, role_balance
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
JUL = dt.date(2026, 7, 15)


@pytest.fixture
def books() -> dict[str, Any]:
    books = fx_books()
    rate(DAY, "1.3684")
    rate(JUL, "1.3500")
    return books


def clearing_balance(org: Any, currency: str = "USD") -> tuple[Any, Any]:
    account = clearing_account(org, currency).gl_account
    from django.db.models import Sum

    from numo9.ledger.models import JournalLine

    with org_context(org):
        totals = JournalLine.objects.filter(account=account).aggregate(
            debit=Sum("debit"), credit=Sum("credit"), foreign=Sum("foreign_amount")
        )
    return (D(totals["debit"] or 0) - D(totals["credit"] or 0), D(totals["foreign"] or 0))


def usd_invoice(books: dict[str, Any]) -> Any:
    return approve(
        draft(books, [("1", "1000.00", "sales.ON.standard")], currency="USD"), books["owner"]
    )


def test_usd_invoice_paid_into_a_cad_account_nets_the_clearing_to_zero(
    books: dict[str, Any],
) -> None:
    org = books["org"]
    invoice = usd_invoice(books)
    payment = receive_payment(
        books["customer"],
        books["bank"],  # CAD
        JUL,
        D("1130.00"),
        books["owner"],
        allocations=[(invoice, D("1130.00"))],
        currency="USD",
        bank_amount=D("1520.00"),
    )
    assert (payment.currency, payment.bank_amount) == ("USD", D("1520.00"))
    assert payment.exchange_rate == D("1.3451327434")
    clearing = clearing_account(org, "USD")
    lines = ledger_lines(payment.journal_entry, org)
    assert lines[:3] == [
        (books["bank"].gl_account.code, D("1520.00"), D("0"), None, None),
        (clearing.gl_account.code, D("0"), D("1520.00"), "USD", D("-1130.00")),
        (clearing.gl_account.code, D("1520.00"), D("0"), "USD", D("1130.00")),
    ]
    assert lines[3][1:] == (D("0"), D("1546.29"), "USD", D("-1130.00"))  # AR
    assert lines[4][1:] == (D("26.29"), D("0"), None, None)  # FX loss
    assert clearing_balance(org) == (D("0"), D("0"))
    assert role_balance(org, "ar", books["customer"]) == (D("0"), D("0"))
    with org_context(org):
        assert trial_balance("accounting").balanced
    assert clearing.type == "clearing" and clearing.currency == "USD"
    assert clearing_account(org, "USD").pk == clearing.pk  # one per currency


def test_without_the_cad_amount_the_rate_of_the_day_is_used(books: dict[str, Any]) -> None:
    invoice = usd_invoice(books)
    payment = receive_payment(
        books["customer"],
        books["bank"],
        JUL,
        D("1130.00"),
        books["owner"],
        allocations=[(invoice, D("1130.00"))],
        currency="USD",
    )
    assert (payment.bank_amount, payment.exchange_rate) == (D("1525.50"), D("1.35"))
    assert role_balance(books["org"], "fx_gain_loss")[0] == D("20.79")
    assert clearing_balance(books["org"]) == (D("0"), D("0"))


def test_api_takes_the_currency_and_the_bank_amount(books: dict[str, Any]) -> None:
    invoice = usd_invoice(books)
    client = Client()
    client.force_login(books["owner"])
    made = client.post(
        f"/api/v1/o/{books['org'].public_id}/payments-received",
        {
            "customer": str(books["customer"].public_id),
            "bank_account": str(books["bank"].public_id),
            "date": JUL.isoformat(),
            "amount": "1130.00",
            "currency": "USD",
            "bank_amount": "1520.00",
            "allocations": [{"invoice": str(invoice.public_id), "amount": "1130.00"}],
        },
        content_type="application/json",
    )
    assert made.status_code == 201, made.content
    assert (made.json()["currency"], made.json()["bank_amount"]) == ("USD", "1520.00")


def test_a_payment_into_an_account_of_a_third_currency_is_refused(books: dict[str, Any]) -> None:
    enable(books["org"], "EUR")
    eur = create_bank_account(books["org"], type="chequing", display_name="EUR", currency="EUR")
    invoice = usd_invoice(books)
    with pytest.raises(ReceiptRefused) as refused:
        receive_payment(
            books["customer"],
            eur,
            JUL,
            D("1130.00"),
            books["owner"],
            allocations=[(invoice, D("1130.00"))],
            currency="USD",
        )
    assert refused.value.code == "sales.payment.currency_mismatch"


@pytest.fixture
def purchases() -> dict[str, Any]:
    from numo9.orgsettings.models import TaxRegistration
    from tests.bill_helpers import DAY as BILL_DAY
    from tests.bill_helpers import bill_books
    from tests.payment_helpers import fund

    books = bill_books()
    enable(books["org"])
    rate(BILL_DAY, "1.3684")
    rate(JUL, "1.3500")
    with org_context(books["org"]):
        TaxRegistration(
            organisation=books["org"],
            type="rt",
            number="123456782RT0001",
            effective_from=dt.date(2020, 1, 1),
        ).save()
    books["bank"] = create_bank_account(books["org"], type="chequing", display_name="CAD")
    fund(books, "5000.00")
    return books


def test_usd_bill_paid_from_a_cad_account(purchases: dict[str, Any]) -> None:
    from tests.bill_helpers import bill

    org = purchases["org"]
    posted = approve_bill(
        bill(
            purchases,
            [("1", "500.00")],
            tax="purchase.ON.standard",
            currency="USD",
            supplier_invoice_no="X1",
        ),
        purchases["owner"],
    )
    payment = pay_bill(
        posted, purchases["bank"], JUL, D("565.00"), purchases["owner"], bank_amount=D("770.00")
    )
    assert (payment.currency, payment.bank_amount, payment.realised_fx) == (
        "USD",
        D("770.00"),
        D("3.15"),
    )
    lines = ledger_lines(payment.journal_entry, org)
    assert lines[0][1:] == (D("773.15"), D("0"), "USD", D("565.00"))  # AP
    assert lines[3] == (purchases["bank"].gl_account.code, D("0"), D("770.00"), None, None)
    assert clearing_balance(org) == (D("0"), D("0"))
    assert role_balance(org, "ap", purchases["supplier"]) == (D("0"), D("0"))


def test_cad_bill_from_a_usd_account_is_refused(purchases: dict[str, Any]) -> None:
    from tests.bill_helpers import bill

    usd = create_bank_account(purchases["org"], type="chequing", display_name="US", currency="USD")
    posted = approve_bill(
        bill(purchases, [("1", "100.00")], supplier_invoice_no="X2"), purchases["owner"]
    )
    with pytest.raises(PaymentRefused) as refused:
        pay_bill(posted, usd, JUL, D("100.00"), purchases["owner"])
    assert refused.value.code == "purchases.payment.currency"
