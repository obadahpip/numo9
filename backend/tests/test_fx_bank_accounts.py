"""R-02-T06 — foreign-currency bank accounts (F-01 types with a currency).

Acceptance: the balance is shown in USD and CAD. A USD chequing account receives USD 1,000.00
on 15 Jun (1.3684 → 1,368.40 CAD) and spends USD 200.00 on 15 Jul (1.35 → 270.00 CAD): its
balance is USD 800.00 / CAD 1,098.40 — from the service and the API (``currency_balance`` beside
``ledger_balance``); a customer payment into it (R-02-T04) adds to both; a CAD account has no
``currency_balance``; a spend on a date without a rate is refused (``currencies.rate.missing``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.banking.balances import ledger_balance
from numo9.banking.fx import foreign_balance
from numo9.banking.services import create_bank_account
from numo9.banking.transactions import MoneyLine, MoneySpec, record_bank_transaction
from numo9.ledger.models import Account, LedgerError
from numo9.tenancy.context import org_context
from tests.fx_helpers import DAY, D, fx_books, ledger_lines, rate

pytestmark = pytest.mark.django_db
JUL = dt.date(2026, 7, 15)


@pytest.fixture
def books() -> dict[str, Any]:
    books = fx_books()
    rate(DAY, "1.3684")
    rate(JUL, "1.3500")
    books["usd"] = create_bank_account(
        books["org"], type="chequing", display_name="TD US Dollar", currency="USD"
    )
    with org_context(books["org"]):
        books["sales"] = Account.objects.get(code="4000")
        books["expense"] = Account.objects.filter(subtype="operating_expense").order_by("code")[0]
    return books


def money(books: dict[str, Any], kind: str, day: dt.date, amount: str, account: Any) -> Any:
    with org_context(books["org"]):
        return record_bank_transaction(
            MoneySpec(
                kind=kind,
                bank_account=books["usd"],
                date=day,
                tax_mode="no_tax",
                lines=[MoneyLine(account=account, amount=D(amount), description="x")],
            ),
            user=books["owner"],
        )


def test_balance_in_usd_and_cad(books: dict[str, Any]) -> None:
    received = money(books, "receive", DAY, "1000.00", books["sales"])
    assert ledger_lines(received.journal_entry, books["org"])[-1][1:] == (
        D("1368.40"),
        D("0"),
        "USD",
        D("1000.00"),
    )
    money(books, "spend", JUL, "200.00", books["expense"])
    assert foreign_balance(books["usd"]) == D("800.00")
    assert ledger_balance(books["usd"]) == D("1098.40")
    assert foreign_balance(books["usd"], as_of=DAY) == D("1000.00")
    client = Client()
    client.force_login(books["owner"])
    body = client.get(
        f"/api/v1/o/{books['org'].public_id}/bank-accounts/{books['usd'].public_id}"
    ).json()
    assert (body["currency"], body["currency_balance"], body["ledger_balance"]) == (
        "USD",
        "800.00",
        "1098.40",
    )
    assert body["ledger_currency"] == "CAD"
    listed = client.get(f"/api/v1/o/{books['org'].public_id}/bank-accounts").json()["results"]
    cad = next(row for row in listed if row["currency"] == "CAD")
    assert cad["currency_balance"] is None


def test_a_customer_payment_into_the_usd_account_adds_to_both(books: dict[str, Any]) -> None:
    from numo9.sales.posting import approve
    from numo9.sales.receipts import receive_payment
    from tests.sales_helpers import draft

    invoice = approve(draft(books, [("1", "500.00", "")], currency="USD"), books["owner"])
    receive_payment(
        books["customer"],
        books["usd"],
        JUL,
        D("500.00"),
        books["owner"],
        allocations=[(invoice, D("500.00"))],
    )
    assert (foreign_balance(books["usd"]), ledger_balance(books["usd"])) == (
        D("500.00"),
        D("675.00"),
    )


def test_no_rate_for_the_date_is_refused(books: dict[str, Any]) -> None:
    with pytest.raises(LedgerError) as refused:
        money(books, "spend", dt.date(2026, 1, 5), "10.00", books["expense"])
    assert refused.value.code == "currencies.rate.missing"
