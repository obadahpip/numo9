"""P-02-T09 — foreign-currency invoices are charged in the invoice currency; realised FX via R-02.
Acceptance (gap-11): a USD invoice paid through the link posts the FX gain / loss.

USD invoice of USD 1,130.00 (10 × 100.00 + HST 13 %) at 1.3500 → AR CAD 1,525.50. The payer pays
by card in USD; Stripe settles CAD 1,548.10 (rate 1.3700, balance transaction txn_usd). The success
posts a cross-currency payment into Stripe Clearing: Dr clearing CAD 1,548.10, Cr AR CAD 1,525.50,
Cr FX gain CAD 22.60; the intent was in USD; the online payment keeps clearing_amount 1,548.10.
Stripe's payout of that transaction (fee 46.00) then clears exactly 1,548.10 — no exchange
difference left — and Stripe Clearing nets to 0.00.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from numo9.contacts.models import Address, AddressKind
from numo9.ledger.models import Account, JournalLine, SystemRole
from numo9.payments.events import record_event
from numo9.payments.intents import prepare_intent
from numo9.payments.models import StripePayout
from numo9.payments.paylinks import issue_link
from numo9.payments.processing import process_event
from numo9.payments.resolver import resolve
from numo9.sales.models import Invoice, InvoiceLine
from numo9.sales.posting import approve, recalculate
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.fx_helpers import enable
from tests.paylink_helpers import DAY, intent_event, invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, connect_event, fixture, gl_balance

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    made = invoice_books()
    org = made["org"]
    enable(org)
    with org_context(org):
        who = contact(org, "Lakeview Imports LLC", currency="USD")
        Address(
            organisation=org, contact=who, kind=AddressKind.BILLING, country="CA", province="ON"
        ).save()
        usd = Invoice(
            organisation=org, contact=who, date=DAY, currency="USD", exchange_rate=D("1.3500")
        )
        usd.save()
        InvoiceLine(
            organisation=org,
            document=usd,
            description="Units",
            quantity=D("10"),
            unit_price=D("100.00"),
            account=made["revenue"],
            tax_code=code_for("sales.ON.standard", "sales", DAY, org),
        ).save()
        recalculate(usd)
    made["usd"] = approve(usd, made["owner"])
    return made


@pytest.mark.gap("gap-11")
def test_a_usd_invoice_paid_online_posts_the_fx_gain(books: dict[str, Any]) -> None:
    org, gateway = books["org"], books["gateway"]
    _link, token = issue_link(books["usd"])
    payment, _s = prepare_intent(resolve(token))
    create = [p for n, p in FakeConnectGateway.calls if n == "create_payment_intent"][-1]
    assert (create["currency"], create["amount"], create["methods"]) == ("USD", 113000, ["card"])
    FakeConnectGateway.transactions["txn_usd"] = {
        "id": "txn_usd",
        "object": "balance_transaction",
        "amount": 154810,
        "fee": 4600,
        "currency": "cad",
        "exchange_rate": 1.37,
        "type": "charge",
        "source": "ch_usd",
    }
    intent_event(
        books,
        payment,
        "succeeded",
        latest_charge={
            "id": "ch_usd",
            "balance_transaction": "txn_usd",
            "payment_method_details": {"type": "card", "card": {"brand": "visa", "last4": "4242"}},
        },
    )
    clearing = gateway.clearing_account.gl_account
    with org_context(org):
        payment.refresh_from_db()
        posted = payment.d05_payment
        assert posted is not None and posted.currency == "USD" and posted.amount == D("1130.00")
        fx = Account.objects.get(system_role=SystemRole.FX_GAIN_LOSS)
        lines = {
            row.account_id: (row.debit, row.credit)
            for row in JournalLine.objects.filter(entry=posted.journal_entry)
        }
        assert lines[clearing.id] == (D("1548.10"), D("0"))
        assert lines[fx.id] == (D("0"), D("22.60"))
        assert sum(c for _d, c in lines.values()) - D("22.60") == D("1525.50")  # AR relieved
    assert payment.clearing_amount == D("1548.10") and payment.balance_transaction_id == "txn_usd"
    # Stripe pays the CAD out: clearing back to zero, no exchange difference on the payout
    FakeConnectGateway.balance_transactions["po_usd"] = [
        FakeConnectGateway.transactions["txn_usd"],
        {"id": "txn_po", "type": "payout", "amount": -150210, "fee": 0, "currency": "cad"},
    ]
    payout = fixture("payout_paid") | {"id": "po_usd", "amount": 150210}
    row, _c = record_event(connect_event("payout.paid", payout, account=gateway.stripe_account_id))
    process_event(row.pk)
    with org_context(org):
        made = StripePayout.objects.get(payout_id="po_usd")
        assert (made.gross, made.fees, made.amount, made.fx_difference) == (
            D("1548.10"),
            D("46.00"),
            D("1502.10"),
            D("0.00"),
        )
        assert D(gl_balance(org, clearing)) == D("0.00")
