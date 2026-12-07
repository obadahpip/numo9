"""Books for the refund / dispute tests (P-05): the P-02 seller (Maple & Pine, Ontario, connected
to Stripe — the fake gateway) whose invoice 101 (1,130.00 = 1,000.00 + HST 130.00) was paid
online by card: a succeeded ``OnlinePayment`` with its D-05 payment in Stripe Clearing, its charge
``ch_…`` and balance transaction."""

from __future__ import annotations

from typing import Any

from tests.payments_helpers import FakeConnectGateway


def paid_online(method: str = "card") -> dict[str, Any]:
    from numo9.payments.intents import prepare_intent
    from numo9.payments.paylinks import issue_link
    from numo9.payments.resolver import resolve
    from tests.paylink_helpers import intent_event, invoice_books

    books = invoice_books()
    _link, token = issue_link(books["invoice"])
    payment, _secret = prepare_intent(resolve(token))
    charge = {
        "id": f"ch_paid{payment.pk:06d}",
        "object": "charge",
        "balance_transaction": f"txn_paid{payment.pk:06d}",
        "payment_method_details": (
            {"type": "card", "card": {"brand": "visa", "last4": "4242"}}
            if method == "card"
            else {"type": "acss_debit", "acss_debit": {"bank_name": "TD", "last4": "6789"}}
        ),
    }
    outcome = intent_event(
        books,
        payment,
        "processing" if method == "acss_debit" else "succeeded",
        latest_charge=charge,
    )
    assert outcome == "processed"
    payment.refresh_from_db()
    books["payment"] = payment
    books["charge"] = charge["id"]
    return books


def stripe_refund(books: dict[str, Any], amount_cents: int, **fields: Any) -> dict[str, Any]:
    """A Stripe refund object of the payment's charge (as the dashboard or the API makes it)."""
    payment = books["payment"]
    data = {
        "id": fields.pop("id", f"re_dash{len(FakeConnectGateway.refunds) + 1:06d}"),
        "object": "refund",
        "amount": amount_cents,
        "currency": payment.currency.lower(),
        "charge": books["charge"],
        "payment_intent": payment.payment_intent_id,
        "status": "succeeded",
        "reason": "requested_by_customer",
        "metadata": {},
        "created": 1765000000,
    }
    data.update(fields)
    return data


def stripe_dispute(
    books: dict[str, Any], status: str = "needs_response", **fields: Any
) -> dict[str, Any]:
    """A Stripe dispute object on the payment's charge (fee 15.00 in its balance transaction)."""
    payment = books["payment"]
    data = {
        "id": "dp_birch000001",
        "object": "dispute",
        "amount": int(payment.amount * 100),
        "currency": payment.currency.lower(),
        "charge": books["charge"],
        "payment_intent": payment.payment_intent_id,
        "reason": "fraudulent",
        "status": status,
        "evidence_details": {"due_by": 1766102399, "has_evidence": False, "submission_count": 0},
        "balance_transactions": [
            {"id": "txn_dispute01", "amount": -int(payment.amount * 100), "fee": 1500}
        ],
    }
    data.update(fields)
    return data
