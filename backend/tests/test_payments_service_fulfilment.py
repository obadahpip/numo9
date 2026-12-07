"""P-03-T04 — ``checkout.session.completed`` / ``async_payment_succeeded`` → the practice's invoice
(D-03a) and payment (D-05) in its billing organisation. Acceptance: one invoice per session even
on replay.

Covers: Ana pays the T2 year-end package by card; the completed event — delivered three times
(three event ids, as Stripe re-sends) and replayed once with the same id — makes ONE approved
invoice in Lakeview CPA's books for Maple & Pine (1,850.00 + HST 240.50 = 2,090.50, the snapshot
line and tax code), ONE online payment on the practice's gateway with its D-05 payment (Dr Stripe
Clearing 2,090.50 / Cr AR), the invoice paid, the purchase fulfilled with its links; a PAD session
completes unpaid (processing, nothing posted) and fulfils when the debit clears, once; a session
without Numo9 metadata or unknown to Numo9 is ignored.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

import pytest
from django.test import override_settings

from numo9.ledger.models import JournalLine
from numo9.payments.checkout import start_checkout
from numo9.payments.models import OnlinePayment, PurchaseStatus, ServicePurchase
from numo9.practice import catalogue
from numo9.sales.current import open_balance
from numo9.sales.models import CustomerPayment, Invoice, InvoiceLine
from numo9.sales.receipts import ar_account
from numo9.tenancy.context import org_context, practice_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, gl_balance
from tests.shop_helpers import DAY, ShopWorld, checkout_event

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    FakeConnectGateway.reset()
    monkeypatch.setattr(catalogue, "today", lambda: DAY)
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def w() -> ShopWorld:
    return ShopWorld(client_books=True)


def reload(w: ShopWorld, purchase: ServicePurchase) -> ServicePurchase:
    with practice_context(w.firm):
        found: ServicePurchase = ServicePurchase.objects.get(pk=purchase.pk)
    return found


def test_a_replayed_completion_makes_one_invoice_and_payment(w: ShopWorld) -> None:
    purchase = start_checkout(w.year_end, w.maple, w.ana)
    outcomes = [checkout_event(w, purchase) for _ in range(3)]
    assert outcomes == ["processed"] * 3
    assert checkout_event(w, purchase, event_id="evt_conn_replay") == "processed"
    assert checkout_event(w, purchase, event_id="evt_conn_replay") == "skipped"
    purchase = reload(w, purchase)
    assert purchase.status == PurchaseStatus.FULFILLED and purchase.fulfilled_at is not None
    books = w.books
    with org_context(books):
        assert Invoice.objects.count() == 1 and OnlinePayment.objects.count() == 1
        assert CustomerPayment.objects.count() == 1
        invoice = Invoice.objects.get()
        assert purchase.invoice_id == invoice.pk and purchase.invoice_number == invoice.number
        assert invoice.contact.display_name == "Maple & Pine Supply Co."
        assert (invoice.subtotal, invoice.tax_total, invoice.total) == (
            D("1850.00"),
            D("240.50"),
            D("2090.50"),
        )
        [line] = InvoiceLine.objects.filter(document=invoice)
        assert (line.description, line.quantity, line.unit_price) == (
            "T2 year-end package",
            D("1.00"),
            D("1850.00"),
        )
        assert line.tax_code.code == "sales.ON.standard"
        assert invoice.status == "paid" and open_balance(invoice) == D("0.00")
        payment = OnlinePayment.objects.get()
        assert purchase.online_payment_id == payment.pk
        assert payment.gateway == w.gateway and payment.status == "succeeded"
        assert payment.payment_intent_id == purchase.payment_intent_id
        posted = payment.d05_payment
        assert posted is not None and posted.amount == D("2090.50")
        clearing = posted.bank_account
        assert clearing.display_name == "Stripe Clearing" and clearing.type == "clearing"
        lines = JournalLine.objects.filter(entry=posted.journal_entry)
        assert {(row.account_id, row.debit, row.credit) for row in lines} == {
            (clearing.gl_account_id, D("2090.50"), D("0")),
            (ar_account().id, D("0"), D("2090.50")),
        }
        assert gl_balance(books, ar_account()) == D("0.00")  # invoiced then paid


def test_pad_completes_unpaid_then_fulfils_once(w: ShopWorld) -> None:
    purchase = start_checkout(w.year_end, w.maple, w.ana)
    checkout_event(w, purchase, payment_status="unpaid")
    purchase = reload(w, purchase)
    assert purchase.status == PurchaseStatus.PROCESSING and purchase.invoice_id is None
    with org_context(w.books):
        assert Invoice.objects.count() == 0
    checkout_event(w, purchase, "async_payment_succeeded")
    checkout_event(w, purchase, "async_payment_succeeded")
    checkout_event(w, purchase)  # a late completed event after it cleared
    purchase = reload(w, purchase)
    assert purchase.status == PurchaseStatus.FULFILLED
    with org_context(w.books):
        assert Invoice.objects.count() == 1 and CustomerPayment.objects.count() == 1


def test_foreign_sessions_are_ignored(w: ShopWorld) -> None:
    purchase = start_checkout(w.year_end, w.maple, w.ana)
    assert checkout_event(w, purchase, metadata={}) == "processed"
    assert checkout_event(w, purchase, id="cs_test_unknown") == "processed"
    assert reload(w, purchase).status == PurchaseStatus.OPEN
    with org_context(w.books):
        assert Invoice.objects.count() == 0
