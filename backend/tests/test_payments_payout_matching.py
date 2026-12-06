"""P-01-T10 — payout ↔ bank statement auto-match suggestion (F-05) by amount ± 0.00 and a 3-day
window ([EXTRA] E8). Acceptance: an imported payout line is suggested once.

After a Stripe payout of $1,472.41 (arrival 2026-12-12) posts to the operating chequing account,
the imported statement deposit "STRIPE PAYOUT" of 1,472.41 two days later gets exactly one
suggestion for that payout — first, kind stripe_payout, reasons amount + date + payout bonus +
reference — even with the account's suggestion window set to 1 day; a deposit one cent off, or
four days away with a 1-day window, gets no payout suggestion; once the line is matched the
payout is not suggested to another identical deposit; the transfer and invoice behaviour of F-05
is unchanged (the existing suggestion tests run alongside).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pytest
from django.test import override_settings

from numo9.banking.reconciliation.matching import match
from numo9.banking.reconciliation.suggestions import suggest
from numo9.payments.events import record_event
from numo9.payments.processing import process_event
from numo9.tenancy.context import org_context
from tests.bank_rule_helpers import statement_line
from tests.payments_helpers import (
    FAKE_PATH,
    FakeConnectGateway,
    charge_into_clearing,
    connect_event,
    connected_books,
    fixture,
)

pytestmark = pytest.mark.django_db
PAYOUT = "po_1QmaplePAYOUT001"
ARRIVAL = dt.date(2026, 12, 12)


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    FakeConnectGateway.balance_transactions[PAYOUT] = fixture("payout_balance_transactions")  # type: ignore[assignment]
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    made = connected_books()
    charge_into_clearing(made, "1017.00")
    charge_into_clearing(made, "500.00")
    bank = made["bank"]
    with org_context(made["org"]):
        bank.is_reconciled_tracking = True
        bank.reconciliation_date_window = 1
        bank.save()
    row, _ = record_event(
        connect_event(
            "payout.paid", fixture("payout_paid"), account=made["gateway"].stripe_account_id
        )
    )
    process_event(row.pk)
    return made


def deposit(books: dict[str, Any], amount: str, day: dt.date, text: str = "STRIPE PAYOUT") -> Any:
    with org_context(books["org"]):
        return statement_line(books["org"], books["bank"], amount, text, date=day)


def payout_suggestions(line: Any) -> list[Any]:
    with org_context(line.organisation):
        return [
            s
            for s in suggest(line, limit=10)
            if s.ledger and s.ledger.source_kind == "stripe_payout"
        ]


def test_the_imported_payout_line_is_suggested_once(books: dict[str, Any]) -> None:
    line = deposit(books, "1472.41", ARRIVAL + dt.timedelta(days=2), f"STRIPE PAYOUT {PAYOUT}")
    with org_context(books["org"]):
        found = suggest(line, limit=10)
    top = found[0]
    assert top.ledger is not None
    assert top.ledger.source_kind == "stripe_payout" and top.ledger.source_type == "payments.payout"
    assert top.reasons["payout"] == 20 and top.reasons["amount"] == 40
    assert top.reasons["reference"] == 15 and top.days == 2
    assert len(payout_suggestions(line)) == 1
    body = top.as_dict()
    assert body["ledger_line"]["kind"] == "stripe_payout" and body["amount"] == "1472.41"


def test_amount_and_window_rules(books: dict[str, Any]) -> None:
    assert payout_suggestions(deposit(books, "1472.40", ARRIVAL)) == []
    assert payout_suggestions(deposit(books, "1472.41", ARRIVAL + dt.timedelta(days=4))) == []
    assert len(payout_suggestions(deposit(books, "1472.41", ARRIVAL - dt.timedelta(days=3)))) == 1


def test_a_matched_payout_is_not_suggested_again(books: dict[str, Any]) -> None:
    first = deposit(books, "1472.41", ARRIVAL)
    [suggestion] = payout_suggestions(first)
    with org_context(books["org"]):
        match([first], [suggestion.ledger.ref], user=books["owner"])
    second = deposit(books, "1472.41", ARRIVAL + dt.timedelta(days=1))
    assert payout_suggestions(second) == []
