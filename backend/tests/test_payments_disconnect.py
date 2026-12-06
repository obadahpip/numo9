"""P-01-T16 — disconnecting Stripe (backend). Acceptance: a pending payment → refusal message.

Covers: a payout waiting to be booked (and any registered pending source, e.g. P-02's processing
PAD payments) refuses the disconnect with 409 payments.disconnect.pending naming how many and how
much (GET shows the same list); without the typed DISCONNECT → 400; nothing pending → the gateway
is disconnected (status, who, when; audit event), the screen data says "not connected" and the
organisation can connect a new account; payouts Stripe still sends for the old account are booked.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client, override_settings

from numo9.audit.models import AuditEvent
from numo9.payments import disconnect as disconnect_module
from numo9.payments.events import record_event
from numo9.payments.models import PaymentGatewayAccount, StripePayout
from numo9.payments.processing import process_event
from numo9.tenancy.context import org_context
from tests.entitlement_helpers import package, subscribe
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
    FakeConnectGateway.balance_transactions[PAYOUT] = fixture("payout_balance_transactions")
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = connected_books()
    subscribe(books["org"], package("essentials", ["accounting"]))
    charge_into_clearing(books, "1017.00")
    charge_into_clearing(books, "500.00")
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["url"] = f"/api/v1/o/{books['org'].public_id}/payments/gateway/disconnect"
    return books


def post(ctx: dict[str, Any], confirm: str = "DISCONNECT") -> Any:
    return ctx["client"].post(ctx["url"], {"confirm": confirm}, content_type="application/json")


def test_a_pending_payment_refuses_the_disconnect(ctx: dict[str, Any]) -> None:
    gateway = ctx["gateway"]
    gateway.payout_account = None
    gateway.save()
    row, _ = record_event(
        connect_event("payout.paid", fixture("payout_paid"), account=gateway.stripe_account_id)
    )
    process_event(row.pk)  # waits for a payouts account: pending
    disconnect_module.PENDING_SOURCES.append(
        lambda g: (1, Decimal("1250.00"), "PAD payments processing")
    )
    try:
        listed = ctx["client"].get(ctx["url"]).json()
        assert listed["count"] == 2 and listed["amount"] == "2722.41"
        refused = post(ctx)
    finally:
        disconnect_module.PENDING_SOURCES.pop()
    assert refused.status_code == 409
    body = refused.json()
    assert body["code"] == "payments.disconnect.pending"
    assert body["detail"] == (
        "2 payment(s) are still pending ($2,722.41): wait until they settle, then disconnect."
    )
    assert [p["label"] for p in body["pending"]["parts"]] == [
        "payouts to book",
        "PAD payments processing",
    ]
    gateway.refresh_from_db()
    assert gateway.is_active and gateway.status == "active"


def test_typed_confirmation_then_disconnect_and_reconnect(ctx: dict[str, Any]) -> None:
    org, gateway = ctx["org"], ctx["gateway"]
    assert post(ctx, "disconnect please").status_code == 400
    response = post(ctx)
    assert response.status_code == 200
    assert (
        response.json()["connected"] is False
        and response.json()["card"]["state"] == "not_connected"
    )
    gateway.refresh_from_db()
    assert gateway.status == "disconnected" and gateway.disconnected_by == ctx["owner"]
    with org_context(org):
        assert AuditEvent.objects.filter(action="payments.gateway.disconnected").count() == 1
    # Stripe still pays out what it held: booked against the old account
    row, _ = record_event(
        connect_event("payout.paid", fixture("payout_paid"), account=gateway.stripe_account_id)
    )
    process_event(row.pk)
    with org_context(org):
        assert StripePayout.objects.get().journal_entry is not None
    # connect again: a new account, the slot was free
    again = ctx["client"].post(f"/api/v1/o/{org.public_id}/payments/gateway/connect")
    assert again.status_code == 200
    assert PaymentGatewayAccount.objects.filter(organisation=org).count() == 2
