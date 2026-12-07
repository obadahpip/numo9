"""P-05-T04 — ``charge.refunded`` / ``refund.updated`` (incl. refunds created in the Stripe
dashboard) → local records. Acceptance: a dashboard-created refund appears once.

Covers: a 250.00 refund made in the Stripe dashboard arrives as charge.refunded, refund.created
and refund.updated (and charge.refunded again) → ONE OnlineRefund (source dashboard, stripe id,
amount, status) posted once (Dr AR / Cr Stripe Clearing 250.00, the invoice owes 250.00); a
refund made in Numo9 seen again in charge.refunded is not recorded twice and nothing re-posts; a
refund whose answer was lost (no Stripe id yet) is matched by its metadata; a refund Stripe then
fails → the posting reversed, the credit given back to the invoice (owes nothing again), status
failed, the payment succeeded again; refunds of unknown payments are ignored.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from numo9.ledger.models import JournalEntry
from numo9.payments.events import record_event
from numo9.payments.models import OnlineRefund
from numo9.payments.processing import process_event
from numo9.payments.refunds import refund, refundable
from numo9.sales.current import open_balance
from numo9.tenancy.context import org_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, connect_event
from tests.refund_helpers import paid_online, stripe_refund

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    return paid_online()


def deliver(books: dict[str, Any], kind: str, obj: dict[str, Any]) -> str:
    row, _created = record_event(
        connect_event(kind, obj, account=books["gateway"].stripe_account_id)
    )
    return process_event(row.pk)


def charge_refunded(books: dict[str, Any], *refunds: dict[str, Any]) -> dict[str, Any]:
    payment = books["payment"]
    return {
        "id": books["charge"],
        "object": "charge",
        "payment_intent": payment.payment_intent_id,
        "amount_refunded": sum(int(r["amount"]) for r in refunds),
        "refunded": False,
        "refunds": {"object": "list", "data": list(refunds)},
    }


def rows(books: dict[str, Any]) -> list[OnlineRefund]:
    with org_context(books["org"]):
        return list(OnlineRefund.objects.order_by("id"))


def owed(books: dict[str, Any]) -> Decimal:
    with org_context(books["org"]):
        books["invoice"].refresh_from_db()
        return open_balance(books["invoice"])


def test_a_dashboard_refund_appears_once(books: dict[str, Any]) -> None:
    dashboard = stripe_refund(books, 25000, id="re_dash000001")
    assert deliver(books, "charge.refunded", charge_refunded(books, dashboard)) == "processed"
    deliver(books, "refund.created", dashboard)
    deliver(books, "refund.updated", dashboard)
    deliver(books, "charge.refunded", charge_refunded(books, dashboard))
    [row] = rows(books)
    assert (row.stripe_refund_id, row.source, row.amount, row.status) == (
        "re_dash000001",
        "dashboard",
        D("250.00"),
        "succeeded",
    )
    assert row.journal_entry is not None
    with org_context(books["org"]):
        assert JournalEntry.objects.filter(source_type="sales.credit_refund").count() == 1
        books["payment"].refresh_from_db()
        assert refundable(books["payment"]) == D("880.00")
    assert owed(books) == D("250.00")


def test_a_numo9_refund_seen_again_and_a_lost_answer(books: dict[str, Any]) -> None:
    made = refund(books["payment"], D("100.00"), books["owner"])
    seen = stripe_refund(books, 10000, id=made.stripe_refund_id)
    deliver(books, "charge.refunded", charge_refunded(books, seen))
    deliver(books, "refund.updated", seen)
    assert [r.pk for r in rows(books)] == [made.pk]
    with org_context(books["org"]):
        assert JournalEntry.objects.filter(source_type="sales.credit_refund").count() == 1
        lost = OnlineRefund.objects.create(
            organisation=books["org"],
            payment=books["payment"],
            amount=D("50.00"),
            idempotency_key="lost-1",
        )
    deliver(
        books,
        "refund.updated",
        stripe_refund(
            books, 5000, id="re_lost00001", metadata={"numo9_refund": str(lost.public_id)}
        ),
    )
    lost.refresh_from_db()
    assert lost.stripe_refund_id == "re_lost00001" and len(rows(books)) == 2


def test_a_failed_refund_is_reversed(books: dict[str, Any]) -> None:
    made = refund(books["payment"], D("1130.00"), books["owner"])
    assert owed(books) == D("1130.00")
    deliver(
        books,
        "refund.updated",
        stripe_refund(
            books,
            113000,
            id=made.stripe_refund_id,
            status="failed",
            failure_reason="lost_or_stolen_card",
        ),
    )
    with org_context(books["org"]):
        made.refresh_from_db()
        assert made.status == "failed" and made.reversal_entry is not None
        assert made.failure_message == "lost_or_stolen_card"
        books["payment"].refresh_from_db()
        assert books["payment"].status == "succeeded"
        assert refundable(books["payment"]) == D("1130.00")
    assert owed(books) == D("0.00")  # the money stayed: the invoice is paid again


def test_unknown_payments_are_ignored(books: dict[str, Any]) -> None:
    other = stripe_refund(
        books, 100, id="re_other0001", payment_intent="pi_elsewhere", charge="ch_x"
    )
    assert deliver(books, "refund.updated", other) == "processed"
    assert rows(books) == []
