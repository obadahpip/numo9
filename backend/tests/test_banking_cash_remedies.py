"""F-07-T06 — remedy suggestions for a negative balance: a transfer from a funded account, or a
Shareholder-loan entry, for the shortfall.

Acceptance: the teardown scenario (REFINED's journal 1 posted, journal 2 refused) suggests
"Dr 1000 Petty Cash 994.17 / Cr 2900 Shareholder Loan 994.17" — no other account can fund it;
with a funded chequing account, "Fund Petty Cash from TD Chequing" for 994.17 comes first. An
account the transfer would itself overdraw (today or on a later day), a credit card and an
archived account are never suggested; a ledger bank account without a bank profile gets the loan
entry only; a chart without a Shareholder Loan gets the transfer only (the template's "Due to
shareholder" stands in for it). The remedies come with every shortfall the APIs return: the
journals API (refusal and ``check``), spend money and transfers.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.banking.remedies import suggest
from numo9.banking.services import create_bank_account
from numo9.banking.transfers import record_transfer
from numo9.ledger.cash_guard import shortfalls
from numo9.ledger.models import Account
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec, validate_journal
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.assurance_helpers import POSTED_AT, at
from tests.journal_helpers import people
from tests.ledger_helpers import account

pytestmark = pytest.mark.django_db
D = Decimal
JUNE_3, JUNE_15 = dt.date(2026, 6, 3), dt.date(2026, 6, 15)
LOAN_ENTRY = "Dr 1000 Petty Cash 994.17 / Cr 2900 Shareholder Loan 994.17"
REASON = "Owner paid the Ontario filing from personal funds."


@pytest.fixture
def books() -> dict[str, Any]:
    org = Organisation.objects.create(name="REFINED Interiors Inc.", time_zone="America/Toronto")
    found: dict[str, Any] = {"org": org, **people(org)}
    found["petty"] = create_bank_account(org, type="cash", display_name="Petty Cash")
    with org_context(org):
        for code, name, subtype in (
            ("2900", "Shareholder Loan", "non_current_liability"),
            ("3000", "Share capital", "share_capital"),
            ("5590", "Business Fees & Licenses", "operating_expense"),
            ("5920", "Travel", "operating_expense"),
        ):
            found[code] = account(org, code, name, subtype=subtype)
    return found


def _move(books: dict[str, Any], debit: Account, credit: Account, amount: str, day: dt.date) -> Any:
    spec = JournalSpec(
        date=day,
        lines=(LineSpec(debit, debit=D(amount)), LineSpec(credit, credit=D(amount))),
    )
    with org_context(books["org"]), at(POSTED_AT):
        return post_journal(spec)  # history, as an import brings it in


def _deposit(books: dict[str, Any], bank: Any, amount: str, day: dt.date = JUNE_3) -> None:
    _move(books, bank.gl_account, books["3000"], amount, day)


def _remedies(books: dict[str, Any], amount: str = "576.95", day: dt.date = JUNE_15) -> list[Any]:
    """The remedies of a journal crediting Petty Cash ``amount`` on ``day`` (after journal 1)."""
    with org_context(books["org"]):
        checked = validate_journal(
            JournalSpec(
                date=day,
                lines=(
                    LineSpec(books["5920"], debit=D(amount)),
                    LineSpec(books["petty"].gl_account, credit=D(amount)),
                ),
            )
        )
        (found,) = shortfalls(checked, books["org"], today=JUNE_15)
        return suggest(found)


@pytest.fixture
def journal1(books: dict[str, Any]) -> None:
    _move(books, books["5590"], books["petty"].gl_account, "417.22", JUNE_3)


@pytest.mark.usefixtures("journal1")
def test_teardown_suggests_the_shareholder_loan_for_994_17(books: dict[str, Any]) -> None:
    (loan,) = _remedies(books)
    assert loan["kind"] == "shareholder_loan"
    assert loan["entry"] == LOAN_ENTRY
    assert (loan["amount"], loan["date"]) == ("994.17", "2026-06-15")
    assert loan["label"] == "Record as owner paid (Shareholder Loan)"
    assert [(row["account"]["code"], row["debit"], row["credit"]) for row in loan["lines"]] == [
        ("1000", "994.17", "0.00"),
        ("2900", "0.00", "994.17"),
    ]


@pytest.mark.usefixtures("journal1")
def test_a_funded_account_comes_first_as_a_transfer(books: dict[str, Any]) -> None:
    org = books["org"]
    chequing = create_bank_account(org, type="chequing", display_name="TD Chequing")
    savings = create_bank_account(org, type="savings", display_name="TD Savings")
    _deposit(books, chequing, "5000.00")
    _deposit(books, savings, "1200.00")
    transfer, loan = _remedies(books)
    assert transfer == {
        "kind": "transfer",
        "label": "Fund Petty Cash from TD Chequing",
        "amount": "994.17",
        "date": "2026-06-15",
        "from_account": {
            "id": str(chequing.public_id),
            "name": "TD Chequing",
            "balance": "5000.00",
        },
        "to_account": {"id": str(books["petty"].public_id), "name": "Petty Cash"},
    }
    assert loan["kind"] == "shareholder_loan"


@pytest.mark.usefixtures("journal1")
def test_accounts_that_cannot_fund_it_are_never_suggested(books: dict[str, Any]) -> None:
    org = books["org"]
    short = create_bank_account(org, type="chequing", display_name="Short Chequing")
    _deposit(books, short, "900.00")  # less than 994.17
    later = create_bank_account(org, type="chequing", display_name="Later Chequing")
    _deposit(books, later, "2000.00")
    _move(books, books["5920"], later.gl_account, "1500.00", dt.date(2026, 7, 1))  # trough
    card = create_bank_account(org, type="credit_card", display_name="TD Visa")
    _move(books, card.gl_account, books["3000"], "5000.00", JUNE_3)  # a credit balance
    archived = create_bank_account(org, type="chequing", display_name="Old Chequing")
    _deposit(books, archived, "5000.00")
    with org_context(org):
        archived.archived_at = timezone.now()
        archived.save()
    assert [r["kind"] for r in _remedies(books)] == ["shareholder_loan"]


def test_unprofiled_bank_account_gets_the_loan_entry_only(books: dict[str, Any]) -> None:
    org = books["org"]
    chequing = create_bank_account(org, type="chequing", display_name="TD Chequing")
    _deposit(books, chequing, "5000.00")
    with org_context(org):
        loose = account(org, "1090", "Old float", subtype="bank")
        checked = validate_journal(
            JournalSpec(
                date=JUNE_15,
                lines=(
                    LineSpec(books["5920"], debit=D("50.00")),
                    LineSpec(loose, credit=D("50.00")),
                ),
            )
        )
        (found,) = shortfalls(checked, org, today=JUNE_15)
    (loan,) = suggest(found)
    assert loan["entry"] == "Dr 1090 Old float 50.00 / Cr 2900 Shareholder Loan 50.00"


@pytest.mark.usefixtures("journal1")
def test_without_a_shareholder_loan_the_template_due_to_shareholder_stands_in(
    books: dict[str, Any],
) -> None:
    org = books["org"]
    with org_context(org):
        Account.objects.filter(pk=books["2900"].pk).update(code="2950", name_i18n={"en-ca": "Loan"})
        assert _remedies(books) == []
        account(org, "2600", "Due to shareholder", subtype="current_liability")
    (loan,) = _remedies(books)
    assert loan["entry"] == "Dr 1000 Petty Cash 994.17 / Cr 2600 Due to shareholder 994.17"


# ---- through the APIs --------------------------------------------------------------------


def _browser(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def _post(client: Client, org: Organisation, path: str, payload: dict[str, Any]) -> Any:
    with at(POSTED_AT):
        return client.post(
            f"/api/v1/o/{org.public_id}/{path}", payload, content_type="application/json"
        )


def _journal2(books: dict[str, Any]) -> dict[str, Any]:
    return {
        "date": "2026-06-15",
        "narration": "Las Vegas Trade Show",
        "lines": [
            {"account": str(books["5920"].public_id), "debit": "576.95"},
            {"account": str(books["petty"].gl_account.public_id), "credit": "576.95"},
        ],
    }


@pytest.mark.usefixtures("journal1")
def test_journals_api_refusal_and_check_carry_the_remedies(books: dict[str, Any]) -> None:
    org = books["org"]
    for client, path in (
        (_browser(books["owner"]), "journals"),  # 409 blocked
        (_browser(books["adviser"]), "journals"),  # 422 reason required
        (_browser(books["owner"]), "journals/check"),  # before saving
    ):
        answer = _post(client, org, path, _journal2(books))
        assert answer.status_code in (200, 409, 422), answer.content
        (shortfall,) = answer.json()["shortfalls"]
        assert [r["entry"] for r in shortfall["remedies"]] == [LOAN_ENTRY]


def test_spend_and_transfer_refusals_carry_the_remedies(books: dict[str, Any]) -> None:
    org = books["org"]
    chequing = create_bank_account(org, type="chequing", display_name="TD Chequing")
    _deposit(books, chequing, "5000.00")
    owner = _browser(books["owner"])
    spend = _post(
        owner,
        org,
        "bank-transactions",
        {
            "kind": "spend",
            "bank_account": str(books["petty"].public_id),
            "date": "2026-06-15",
            "tax_mode": "no_tax",
            "lines": [{"account": str(books["5920"].public_id), "amount": "576.95"}],
        },
    )
    assert spend.status_code == 409, spend.content
    remedies = spend.json()["shortfalls"][0]["remedies"]
    assert [(r["kind"], r["amount"]) for r in remedies] == [
        ("transfer", "576.95"),
        ("shareholder_loan", "576.95"),
    ]
    assert remedies[0]["from_account"]["id"] == str(chequing.public_id)

    transfer = _post(
        owner,
        org,
        "bank-transfers",
        {
            "from_account": str(books["petty"].public_id),
            "to_account": str(chequing.public_id),
            "date": "2026-06-15",
            "amount": "20.00",
        },
    )
    assert transfer.status_code == 409, transfer.content
    assert transfer.json()["shortfalls"][0]["remedies"][0]["label"] == (
        "Fund Petty Cash from TD Chequing"
    )
    # following the suggestion lets the spend through
    with at(POSTED_AT):
        record_transfer(
            chequing, books["petty"], date=JUNE_15, amount=remedies[0]["amount"], user=None
        )
    again = _post(
        owner,
        org,
        "bank-transactions",
        {
            "kind": "spend",
            "bank_account": str(books["petty"].public_id),
            "date": "2026-06-15",
            "tax_mode": "no_tax",
            "lines": [{"account": str(books["5920"].public_id), "amount": "576.95"}],
        },
    )
    assert again.status_code == 201, again.content
