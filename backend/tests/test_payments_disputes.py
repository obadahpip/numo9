"""P-05-T05 — dispute handlers ``charge.dispute.created / updated / closed`` → status,
notifications, posting on lost (reverse + fee), reinstate on won. Acceptance: a lost dispute posts
the reversal and the fee.

Covers: Birch Lane disputes the 1,130.00 card payment: created → one PaymentDispute (fraudulent,
needs response, due by Stripe's deadline), the payment disputed, nothing posted; updated (under
review) and an older event arriving late; closed lost → one journal Dr AR 1,130.00 / Dr Payment
processing fees 15.00 / Cr Stripe Clearing 1,145.00, the invoice owes 1,130.00 again, the payment
can't be refunded any more, owners told; replayed close posts nothing more; won → nothing posted,
payment succeeded; lost then won → reinstated (the loss reversed, the invoice paid again); a
dispute on a payment already partly refunded reverses only what was left.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from numo9.ledger.models import JournalEntry, JournalLine
from numo9.notifications.models import Notification
from numo9.payments.events import record_event
from numo9.payments.invoice_payments import clearing_of
from numo9.payments.models import PaymentDispute
from numo9.payments.processing import process_event
from numo9.payments.refunds import refund, refundable
from numo9.sales.current import open_balance
from numo9.sales.receipts import ar_account
from numo9.tenancy.context import org_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, connect_event
from tests.refund_helpers import paid_online, stripe_dispute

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


def deliver(
    books: dict[str, Any], kind: str, obj: dict[str, Any], created: int | None = None
) -> str:
    row, _new = record_event(
        connect_event(kind, obj, account=books["gateway"].stripe_account_id, created=created)
    )
    return process_event(row.pk)


def dispute(books: dict[str, Any]) -> PaymentDispute:
    with org_context(books["org"]):
        found: PaymentDispute = PaymentDispute.objects.get()
    return found


def owed(books: dict[str, Any]) -> Decimal:
    with org_context(books["org"]):
        books["invoice"].refresh_from_db()
        return open_balance(books["invoice"])


def test_a_lost_dispute_posts_the_reversal_and_the_fee(books: dict[str, Any]) -> None:
    deliver(books, "charge.dispute.created", stripe_dispute(books), created=1765000000)
    opened = dispute(books)
    assert (opened.status, opened.reason, opened.amount, opened.outcome) == (
        "needs_response",
        "fraudulent",
        D("1130.00"),
        "",
    )
    assert (
        opened.evidence_due_by is not None and int(opened.evidence_due_by.timestamp()) == 1766102399
    )
    with org_context(books["org"]):
        books["payment"].refresh_from_db()
        assert books["payment"].status == "disputed"
        assert not JournalEntry.objects.filter(source_type="payments.dispute").exists()
    deliver(
        books, "charge.dispute.updated", stripe_dispute(books, "under_review"), created=1765000100
    )
    deliver(
        books, "charge.dispute.updated", stripe_dispute(books, "needs_response"), created=1765000050
    )
    assert dispute(books).status == "under_review"  # the late, older event changed nothing
    lost = stripe_dispute(books, "lost")
    deliver(books, "charge.dispute.closed", lost, created=1765000200)
    deliver(books, "charge.dispute.closed", lost, created=1765000300)  # re-sent: nothing more
    closed = dispute(books)
    assert (closed.outcome, closed.fee, closed.closed_at is not None) == ("lost", D("15.00"), True)
    with org_context(books["org"]):
        [entry] = JournalEntry.objects.filter(source_type="payments.dispute")
        assert closed.loss_entry_id == entry.pk
        lines = JournalLine.objects.filter(entry=entry).select_related("account")
        clearing = clearing_of(books["payment"]).gl_account
        fees = books["gateway"].fee_account
        assert {(row.account_id, row.debit, row.credit) for row in lines} == {
            (ar_account().id, D("1130.00"), D("0")),
            (fees.id, D("15.00"), D("0")),
            (clearing.id, D("0"), D("1145.00")),
        }
        books["payment"].refresh_from_db()
        assert books["payment"].status == "refunded" and refundable(books["payment"]) == D("0.00")
        notes = list(Notification.objects.filter(title_key="notifications.dispute.closed"))
        assert notes and notes[0].body_params["outcome"] == "lost"
    assert owed(books) == D("1130.00")


def test_won_and_reinstated(books: dict[str, Any]) -> None:
    deliver(books, "charge.dispute.created", stripe_dispute(books), created=1765000000)
    deliver(books, "charge.dispute.closed", stripe_dispute(books, "won"), created=1765000100)
    won = dispute(books)
    assert won.outcome == "won" and won.loss_entry is None
    with org_context(books["org"]):
        books["payment"].refresh_from_db()
        assert books["payment"].status == "succeeded"
    # Lost first, then reinstated (funds returned after an appeal).
    with org_context(books["org"]):
        PaymentDispute.objects.filter(pk=won.pk).update(outcome="", status="needs_response")
    deliver(books, "charge.dispute.closed", stripe_dispute(books, "lost"), created=1765000200)
    assert owed(books) == D("1130.00")
    deliver(books, "charge.dispute.closed", stripe_dispute(books, "won"), created=1765000300)
    back = dispute(books)
    assert back.outcome == "won" and back.reinstate_entry is not None
    assert owed(books) == D("0.00")


def test_a_dispute_after_a_partial_refund_reverses_what_was_left(books: dict[str, Any]) -> None:
    refund(books["payment"], D("130.00"), books["owner"])
    deliver(
        books, "charge.dispute.created", stripe_dispute(books, amount=100000), created=1765000000
    )
    deliver(
        books,
        "charge.dispute.closed",
        stripe_dispute(books, "lost", amount=113000),
        created=1765000100,
    )
    with org_context(books["org"]):
        entry = JournalEntry.objects.get(source_type="payments.dispute")
        ar = JournalLine.objects.get(entry=entry, account=ar_account())
        assert ar.debit == D("1000.00")
    assert owed(books) == D("1130.00")
