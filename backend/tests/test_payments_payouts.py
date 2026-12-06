"""P-01-T09 — ``payout.paid`` → JE Dr bank / Dr fees / Cr Stripe Clearing from the payout's
balance transactions; ``StripePayout``. Acceptance: Stripe Clearing nets to 0 after the payout
(fixture).

Fixture: two card payments in Stripe Clearing ($1,017.00 and $500.00); Stripe's payout
po_1QmaplePAYOUT001 of $1,472.41 with its balance transactions (charges 101700 / fee 2979 and
50000 / fee 1480, the payout's own transaction left out). Covers: the event posts one journal on
the arrival date (Dr Operating chequing 1,472.41 / Dr Payment processing fees 44.59 / Cr Stripe
Clearing 1,517.00, source payments.payout) and Stripe Clearing is back to 0.00; the balance
transactions are read on the connected account; a replayed / re-delivered event posts nothing
more; without a payouts bank account the payout waits (``payout_account_missing``) and posts when
the owner chooses one; ``payout.failed`` reverses a posted payout; a payout of an unknown or
practice account is not booked; the database refuses an amount that isn't gross − fees; RLS.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.test import override_settings

from numo9.ledger.models import JournalLine
from numo9.payments.accounts import set_mapping
from numo9.payments.events import record_event
from numo9.payments.models import StripePayout
from numo9.payments.processing import process_event
from numo9.tenancy.context import org_context
from tests.item_helpers import rls_flags
from tests.payments_helpers import (
    FAKE_PATH,
    FakeConnectGateway,
    charge_into_clearing,
    connect_event,
    connected_books,
    fixture,
    gl_balance,
)

pytestmark = pytest.mark.django_db
PAYOUT = "po_1QmaplePAYOUT001"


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
    return made


def deliver(books: dict[str, Any], event_type: str = "payout.paid", **changes: Any) -> str:
    payout = fixture("payout_paid") | changes
    row, _ = record_event(
        connect_event(event_type, payout, account=books["gateway"].stripe_account_id)
    )
    return process_event(row.pk)


def clearing_balance(books: dict[str, Any]) -> Decimal:
    gateway = books["gateway"]
    with org_context(books["org"]):
        return Decimal(gl_balance(books["org"], gateway.clearing_account.gl_account))


def test_a_payout_posts_and_clearing_nets_to_zero(books: dict[str, Any]) -> None:
    assert clearing_balance(books) == Decimal("1517.00")
    assert deliver(books) == "processed"
    org, gateway = books["org"], books["gateway"]
    with org_context(org):
        payout = StripePayout.objects.get()
        assert (payout.payout_id, payout.status, payout.currency) == (PAYOUT, "paid", "CAD")
        assert (payout.gross, payout.fees, payout.amount) == (
            Decimal("1517.00"),
            Decimal("44.59"),
            Decimal("1472.41"),
        )
        assert payout.arrival_date == dt.date(2026, 12, 12)
        assert payout.problem == "" and payout.bank_account == books["bank"]
        assert [t["id"] for t in payout.transactions] == [
            "txn_1QmapleCHARGE001",
            "txn_1QmapleCHARGE002",
        ]
        entry = payout.journal_entry
        assert entry is not None and entry.source_type == "payments.payout"
        assert entry.date == dt.date(2026, 12, 12)
        lines = {
            line.account.code: (line.debit, line.credit)
            for line in JournalLine.objects.filter(entry=entry).select_related("account")
        }
        assert lines == {
            books["bank"].gl_account.code: (Decimal("1472.41"), Decimal("0")),
            "6040": (Decimal("44.59"), Decimal("0")),
            gateway.clearing_account.gl_account.code: (Decimal("0"), Decimal("1517.00")),
        }
    assert clearing_balance(books) == Decimal("0.00")
    assert (
        "payout_balance_transactions",
        {"account": gateway.stripe_account_id, "payout": PAYOUT},
    ) in FakeConnectGateway.calls


def test_a_replayed_payout_posts_nothing_more(books: dict[str, Any]) -> None:
    deliver(books)
    deliver(books)  # a new event id for the same payout (Stripe re-sends payout.paid)
    with org_context(books["org"]):
        assert StripePayout.objects.count() == 1
        assert JournalLine.objects.filter(entry__source_type="payments.payout").count() == 3
    assert clearing_balance(books) == Decimal("0.00")


def test_without_a_payouts_account_the_payout_waits(books: dict[str, Any]) -> None:
    gateway = books["gateway"]
    gateway.payout_account = None
    gateway.save()
    deliver(books)
    with org_context(books["org"]):
        payout = StripePayout.objects.get()
        assert payout.journal_entry is None and payout.problem == "payout_account_missing"
    assert clearing_balance(books) == Decimal("1517.00")
    set_mapping(gateway, payout=books["bank"])
    with org_context(books["org"]):
        payout.refresh_from_db()
        assert payout.journal_entry is not None and payout.problem == ""
    assert clearing_balance(books) == Decimal("0.00")


def test_a_failed_payout_is_reversed(books: dict[str, Any]) -> None:
    deliver(books)
    deliver(books, "payout.failed", status="failed")
    with org_context(books["org"]):
        payout = StripePayout.objects.get()
        assert payout.status == "failed" and payout.reversal_entry is not None
    assert clearing_balance(books) == Decimal("1517.00")  # the money is back at Stripe


def test_unknown_accounts_are_not_booked(books: dict[str, Any]) -> None:
    row, _ = record_event(
        connect_event("payout.paid", fixture("payout_paid"), account="acct_1Qnobody000001")
    )
    assert process_event(row.pk) == "unknown"
    with org_context(books["org"]):
        assert StripePayout.objects.count() == 0


def test_the_amount_is_gross_less_fees_and_rls(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        StripePayout.objects.create(
            organisation=org,
            gateway=books["gateway"],
            payout_id="po_bad",
            amount=Decimal("10.00"),
            gross=Decimal("10.00"),
            fees=Decimal("1.00"),
            arrival_date=dt.date(2026, 12, 1),
        )
    assert rls_flags("payments_stripepayout") == (True, True)
