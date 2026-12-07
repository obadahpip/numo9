"""P-03-T12 — acceptance of P-03: "checkout creates invoice and payment"; tax correct for an
Ontario organisation (HST 13 %) and a Quebec organisation (GST 5 % + QST 9.975 %).

The F6 flow end to end through the API and the signed Connect webhook (stripe-shaped events, the
fake gateway — no live Stripe): the owner opens the shop, buys at the total shown, Stripe sends
``checkout.session.completed`` (signed, delivered twice), and then

- practice side (billing organisation, D-03a / D-05): one invoice for the client, paid, with the
  tax lines of the client's province; one online payment and its customer payment in Stripe
  Clearing; the tax control accounts hold exactly the tax charged;
- organisation side (E-02): one bill from the practice, paid, the same tax as recoverable input
  tax;
- one engagement, engaged; the purchase fulfilled and listed with its links;
- data validation: both ledgers balance (debits = credits over every posted line).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from decimal import Decimal
from typing import Any
from unittest import mock

import pytest
from django.db.models import Sum
from django.test import Client, override_settings

from numo9.ledger.models import Account, JournalLine
from numo9.payments import tasks
from numo9.payments.models import OnlinePayment, ServicePurchase
from numo9.payments.processing import process_event
from numo9.practice import catalogue
from numo9.practice.models import Engagement
from numo9.purchases.models import Bill
from numo9.sales.models import CustomerPayment, Invoice
from numo9.tenancy.context import org_context, practice_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, connect_event, gl_balance, sign
from tests.shop_helpers import DAY, ShopWorld

pytestmark = pytest.mark.django_db
D = Decimal
SECRET = "whsec_test_" + "s" * 24


@pytest.fixture(autouse=True)
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    FakeConnectGateway.reset()
    monkeypatch.setattr(catalogue, "today", lambda: DAY)
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH, STRIPE_CONNECT_WEBHOOK_SECRET=SECRET):
        yield


def browser(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def deliver(w: ShopWorld, purchase_id: str, capture: Any) -> None:
    """Stripe sends checkout.session.completed (paid), signed, twice (a re-delivery)."""
    with practice_context(w.firm):
        purchase = ServicePurchase.objects.get(public_id=purchase_id)
    session = dict(FakeConnectGateway.sessions[str(purchase.checkout_session_id)])
    session.update(status="complete", payment_status="paid")
    session.pop("line_items", None)
    event = connect_event(
        "checkout.session.completed", session, account=w.gateway.stripe_account_id
    )
    body = json.dumps(event).encode()
    queued: list[int] = []
    with (
        mock.patch.object(tasks.process_connect_event, "delay", side_effect=queued.append),
        capture(execute=True),
    ):
        for _ in range(2):
            answer = Client().post(
                "/webhooks/stripe/connect/",
                body,
                content_type="application/json",
                headers={"Stripe-Signature": sign(body, SECRET)},
            )
            assert answer.status_code == 200
    assert len(queued) == 1
    for pk in queued * 2:
        process_event(pk)


def balanced(org: Any) -> None:
    with org_context(org):
        sums = JournalLine.objects.filter(entry__status__in=("posted", "reversed")).aggregate(
            debit=Sum("debit"), credit=Sum("credit")
        )
    assert sums["debit"] == sums["credit"] and sums["debit"] is not None


def tax_balance(org: Any, role: str) -> Decimal:
    with org_context(org):
        accounts = list(Account.objects.filter(system_role=role))
    return sum((Decimal(gl_balance(org, a)) for a in accounts), D("0"))


def buy_and_pay(w: ShopWorld, org: Any, owner: Any, capture: Any) -> dict[str, Any]:
    client = browser(owner)
    base = f"/api/v1/o/{org.public_id}/portal/services"
    shop = client.get(base).json()
    [practice] = shop["practices"]
    offer = next(s for s in practice["services"] if s["id"] == str(w.year_end.public_id))
    made = client.post(
        f"{base}/{w.year_end.public_id}/buy", {"expected_total": offer["quote"]["total"]}
    )
    assert made.status_code == 200, made.content
    deliver(w, made.json()["purchase"]["id"], capture)
    page = client.get(f"{base}/purchases/{made.json()['purchase']['id']}").json()
    return {"offer": offer, "page": page}


@pytest.mark.parametrize(
    ("province", "tax", "lines"),
    [
        ("ON", "240.50", [("hst", "13", "240.50")]),
        ("QC", "277.04", [("gst", "5", "92.50"), ("qst", "9.975", "184.54")]),
    ],
)
def test_checkout_creates_invoice_and_payment(
    province: str,
    tax: str,
    lines: list[tuple[str, str, str]],
    django_capture_on_commit_callbacks: Any,
) -> None:
    w = ShopWorld(client_books=True)
    org, owner = (w.maple, w.ana) if province == "ON" else (w.bleuet, w.lucie)
    total = D("1850.00") + D(tax)
    seen = buy_and_pay(w, org, owner, django_capture_on_commit_callbacks)
    quote = seen["offer"]["quote"]
    assert quote["province"] == province and quote["total"] == f"{total:.2f}"
    assert [(t["kind"], t["rate"], t["amount"]) for t in quote["tax_lines"]] == lines
    page = seen["page"]
    assert page["status"] == "fulfilled" and page["total"] == f"{total:.2f}"
    assert page["engagement"]["status"] == "engaged" and page["bill"]["outcome"] == "recorded"
    # Practice side: one invoice, paid; one online payment; the tax charged in the control accounts.
    books = w.books
    with org_context(books):
        [invoice] = Invoice.objects.all()
        assert (invoice.subtotal, invoice.tax_total, invoice.total) == (
            D("1850.00"),
            D(tax),
            total,
        )
        assert invoice.status == "paid" and invoice.contact.display_name == org.name
        assert OnlinePayment.objects.get().status == "succeeded"
        assert CustomerPayment.objects.get().amount == total
    for kind, _rate, amount in lines:
        role = {"hst": "gst_hst_payable", "gst": "gst_hst_payable", "qst": "qst_payable"}[kind]
        assert -tax_balance(books, role) == D(amount)
    # Organisation side: one bill from the practice, paid; the tax recoverable.
    with org_context(org):
        [bill] = Bill.objects.all()
        assert (bill.total, bill.tax_total, bill.status) == (total, D(tax), "paid")
        assert bill.contact.display_name == "Lakeview CPA"
        posted = JournalLine.objects.filter(entry=bill.journal_entry).select_related("account")
        fees = [line for line in posted if line.account.name == "Accounting and bookkeeping fees"]
        assert [line.debit for line in fees] == [D("1850.00")]  # the tax isn't a cost …
        assert sum((line.debit for line in posted), D("0")) == total  # … it is recoverable
    # One engagement; the purchase fulfilled once.
    with practice_context(w.firm):
        assert Engagement.objects.count() == 1
        assert ServicePurchase.objects.get().status == "fulfilled"
    balanced(books)
    balanced(org)
