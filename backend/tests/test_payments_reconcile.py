"""P-01-T11 — ``reconcile_stripe_clearing`` command + report (Stripe Clearing vs the Stripe
balance). Acceptance: the report's difference is 0.00 on the fixture.

Fixture (P-01-T09): $1,017.00 + $500.00 in Stripe Clearing. Before the payout Stripe holds
1,472.41 net with 44.59 of fees on the two charges (recent balance transactions): clearing 1,517.00
= 1,472.41 + 44.59 → difference 0.00. After payout po_1QmaplePAYOUT001 posts, clearing 0.00 and
the Stripe balance 0.00 → 0.00. A payment booked in clearing that Stripe never received shows as a
difference (and ``--check`` exits 1); a waiting payout is listed; other currencies are shown apart;
Stripe unreachable is reported, not hidden; ``--json`` and ``--org``.
"""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from numo9.payments.events import record_event
from numo9.payments.processing import process_event
from numo9.payments.reconcile import clearing_report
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


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    transactions = fixture("payout_balance_transactions")
    FakeConnectGateway.balance_transactions[PAYOUT] = transactions
    FakeConnectGateway.recent_transactions = [t for t in transactions if t["type"] != "payout"]
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    made = connected_books()
    charge_into_clearing(made, "1017.00")
    charge_into_clearing(made, "500.00")
    account = made["gateway"].stripe_account_id
    FakeConnectGateway.balances[account] = {
        "available": [{"amount": 0, "currency": "cad"}],
        "pending": [{"amount": 147241, "currency": "cad"}, {"amount": 2500, "currency": "usd"}],
    }
    return made


def pay_out(books: dict[str, Any]) -> None:
    account = books["gateway"].stripe_account_id
    row, _ = record_event(connect_event("payout.paid", fixture("payout_paid"), account=account))
    process_event(row.pk)
    FakeConnectGateway.balances[account] = {
        "available": [{"amount": 0, "currency": "cad"}],
        "pending": [],
    }


def test_before_and_after_the_payout_the_difference_is_zero(books: dict[str, Any]) -> None:
    report = clearing_report(books["gateway"])
    assert report["clearing_balance"] == Decimal("1517.00")
    assert report["stripe_balance"] == Decimal("1472.41")
    assert report["unbooked_fees"] == Decimal("44.59")
    assert report["difference"] == Decimal("0.00")
    assert report["other_currencies"] == {"USD": "25.00"}
    pay_out(books)
    after = clearing_report(books["gateway"])
    assert (after["clearing_balance"], after["stripe_balance"], after["unbooked_fees"]) == (
        Decimal("0.00"),
        Decimal("0.00"),
        Decimal("0.00"),
    )
    assert after["difference"] == Decimal("0.00")
    out = io.StringIO()
    call_command("reconcile_stripe_clearing", check=True, stdout=out)
    assert (
        "difference 0.00" in out.getvalue()
        and "1 account(s) checked, 0 with a difference" in out.getvalue()
    )


def test_a_drift_is_reported_and_fails_the_check(books: dict[str, Any]) -> None:
    charge_into_clearing(books, "10.00")  # booked in clearing, never reached Stripe
    assert clearing_report(books["gateway"])["difference"] == Decimal("10.00")
    with pytest.raises(CommandError, match="1 difference"):
        call_command("reconcile_stripe_clearing", check=True, stdout=io.StringIO())
    out = io.StringIO()
    call_command(
        "reconcile_stripe_clearing", json=True, org=str(books["org"].public_id), stdout=out
    )
    rows = json.loads(out.getvalue().rsplit("]", 1)[0] + "]")
    assert rows[0]["difference"] == "10.00" and rows[0]["account"].startswith("acct_…")


def test_waiting_payouts_and_unreachable_stripe(books: dict[str, Any]) -> None:
    gateway = books["gateway"]
    gateway.payout_account = None
    gateway.save()
    pay_out(books)
    report = clearing_report(gateway)
    assert report["waiting_payouts"] == [PAYOUT]
    FakeConnectGateway.unreachable = True
    err = io.StringIO()
    with pytest.raises(CommandError, match="1 unreachable"):
        call_command("reconcile_stripe_clearing", check=True, stdout=io.StringIO(), stderr=err)
    assert "Stripe not reachable" in err.getvalue()
