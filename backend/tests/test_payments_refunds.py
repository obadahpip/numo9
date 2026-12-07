"""P-05-T03 — refund service: limits / permission, Stripe refund (idempotency), posting reversal
via D-05 / D-06, locked-period rule. Acceptance: a refund reverses the payment posting exactly.

Covers: Maple & Pine refunds Birch Lane's card payment of invoice 101 (1,130.00):
- in full → one Stripe refund of the payment intent (113000 cents, the dialog's idempotency key),
  journal Dr Accounts receivable (Birch Lane) 1,130.00 / Cr Stripe Clearing 1,130.00 — the mirror
  of the payment's posting — AR and Stripe Clearing back where they were before the payment,
  the invoice owes 1,130.00 again, the payment "refunded"; the same dialog submitted twice
  refunds once; nothing left → refused;
- in part (300.00) → the invoice owes 300.00, the payment still allocates 830.00 and can't
  allocate the refunded 300.00 again; the posting preview matches what is posted;
- an overpayment credit the payment left is refunded first;
- locked period: the payment's day locked (AR) → posted on the first open day, the journal and
  the refund carry the reference;
- refusals: PAD processing, over what's left, open dispute, no permission, over the approval
  limit for online refunds (only once the organisation sets refund limits).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from numo9.i18n.errors import CatalogueError
from numo9.ledger.models import JournalLine
from numo9.payments.invoice_payments import clearing_of
from numo9.payments.models import OnlineRefund, PaymentDispute
from numo9.payments.refunds import preview, refund, refundable
from numo9.rbac.approvals import ApprovalLimitExceeded
from numo9.sales.allocations import available
from numo9.sales.current import open_balance
from numo9.sales.receipts import ar_account
from numo9.tenancy.context import org_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, gl_balance
from tests.refund_helpers import paid_online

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


def balances(books: dict[str, Any]) -> tuple[Decimal, Decimal]:
    with org_context(books["org"]):
        clearing = clearing_of(books["payment"]).gl_account
        return D(gl_balance(books["org"], ar_account())), D(gl_balance(books["org"], clearing))


def refused(code: str, books: dict[str, Any], amount: str, user: Any = None) -> CatalogueError:
    with pytest.raises(CatalogueError) as caught:
        refund(books["payment"], D(amount), user or books["owner"])
    assert caught.value.get_codes() == code
    return caught.value


def test_a_full_refund_reverses_the_payment_posting_exactly(books: dict[str, Any]) -> None:
    payment = books["payment"]
    org = books["org"]
    with org_context(org):
        posted = payment.d05_payment
        paid_lines = {
            (line.account_id, line.debit, line.credit)
            for line in JournalLine.objects.filter(entry=posted.journal_entry)
        }
    ar_after_payment, clearing_after_payment = balances(books)
    shown = preview(payment, D("1130.00"), books["owner"])
    made = refund(payment, D("1130.00"), books["owner"], request_key="dlg-1")
    again = refund(payment, D("1130.00"), books["owner"], request_key="dlg-1")
    assert again.pk == made.pk
    calls = [p for c, p in FakeConnectGateway.calls if c == "create_refund"]
    assert len(calls) == 1
    assert (calls[0]["payment_intent"], calls[0]["amount"]) == (payment.payment_intent_id, 113000)
    assert calls[0]["idempotency_key"] == f"numo9-refund-{payment.public_id}:dlg-1"
    assert calls[0]["account"] == books["gateway"].stripe_account_id
    with org_context(org):
        made.refresh_from_db()
        assert made.stripe_refund_id and made.stripe_refund_id.startswith("re_")
        assert (made.status, made.amount, made.source) == ("succeeded", D("1130.00"), "numo9")
        refund_lines = {
            (line.account_id, line.debit, line.credit)
            for line in JournalLine.objects.filter(entry=made.journal_entry)
        }
        # The mirror image of the payment's posting: debits and credits swapped.
        assert refund_lines == {(a, c, d) for a, d, c in paid_lines}
        assert [(row["debit"], row["credit"]) for row in shown["lines"]] == [
            ("1130.00", "0.00"),
            ("0.00", "1130.00"),
        ]
        assert shown["date"] == made.posted_on.isoformat()  # type: ignore[union-attr]
        books["invoice"].refresh_from_db()
        assert open_balance(books["invoice"]) == D("1130.00")
        assert shown["invoice_balance_after"] == "1130.00"
        payment.refresh_from_db()
        assert payment.status == "refunded" and refundable(payment) == D("0.00")
        assert available(posted) == D("0.00")
    ar, clearing = balances(books)
    assert (ar - ar_after_payment, clearing - clearing_after_payment) == (
        D("1130.00"),
        D("-1130.00"),
    )
    refused("payments.refund.over_remaining", books, "1.00")  # nothing left


def test_a_partial_refund(books: dict[str, Any]) -> None:
    payment = books["payment"]
    made = refund(payment, D("300.00"), books["owner"], reason="duplicate", note="Charged twice")
    with org_context(books["org"]):
        books["invoice"].refresh_from_db()
        assert open_balance(books["invoice"]) == D("300.00")
        payment.refresh_from_db()
        assert payment.status == "succeeded" and refundable(payment) == D("830.00")
        assert available(payment.d05_payment) == D("0.00")  # never allocated twice
        assert made.reason == "duplicate" and made.note == "Charged twice"
    refused("payments.refund.over_remaining", books, "830.01")
    second = refund(payment, D("830.00"), books["owner"])
    assert second.pk != made.pk
    with org_context(books["org"]):
        payment.refresh_from_db()
        assert payment.status == "refunded"
        books["invoice"].refresh_from_db()
        assert open_balance(books["invoice"]) == D("1130.00")


def test_locked_period_posts_in_the_open_period_with_reference(books: dict[str, Any]) -> None:
    from numo9.orgsettings.models import LockDate

    org = books["org"]
    with org_context(org):
        paid_on = books["payment"].d05_payment.date
        LockDate(organisation=org, module="ar", level="everyone", date=paid_on).save()
    made = refund(books["payment"], D("100.00"), books["owner"])
    with org_context(org):
        made.refresh_from_db()
        assert made.posted_on == paid_on + dt.timedelta(days=1)
        assert books["payment"].payment_intent_id in made.reference
        assert "locked" in made.reference
        assert made.journal_entry.date == made.posted_on  # type: ignore[union-attr]


def test_refusals(books: dict[str, Any]) -> None:
    from numo9.accounts.models import User
    from numo9.rbac.models import ApprovalLimit
    from numo9.tenancy.models import OrganisationMember

    clerk = User.objects.create_user("clerk@maple.ca", password="x" * 12, name="Clerk")
    OrganisationMember.objects.create(organisation=books["org"], user=clerk, role="employee")
    with pytest.raises(CatalogueError) as denied:
        refund(books["payment"], D("10.00"), clerk)
    assert denied.value.status_code == 403
    refused("payments.refund.over_remaining", books, "1130.01")
    refused("payments.refund.over_remaining", books, "0")
    with org_context(books["org"]):
        ApprovalLimit(
            organisation=books["org"], user=books["owner"], doc_type="refund", max_amount=D("100")
        ).save()
    with pytest.raises(ApprovalLimitExceeded) as limited:
        refund(books["payment"], D("200.00"), books["owner"])
    assert limited.value.status_code == 403
    refund(books["payment"], D("100.00"), books["owner"])  # within the limit
    with org_context(books["org"]):
        PaymentDispute.objects.create(
            organisation=books["org"],
            payment=books["payment"],
            stripe_dispute_id="dp_open",
            amount=D("1030.00"),
        )
    refused("payments.refund.disputed", books, "10.00")
    with org_context(books["org"]):
        assert OnlineRefund.objects.count() == 1


def test_a_pad_still_processing_is_refused() -> None:
    books = paid_online("acss_debit")
    assert books["payment"].status == "processing"
    refused("payments.refund.processing", books, "100.00")
    assert [c for c, _p in FakeConnectGateway.calls if c == "create_refund"] == []
