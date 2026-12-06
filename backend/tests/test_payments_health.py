"""P-01-T12 — the status card's data: local aggregates + background check; never calls Stripe on
render. Acceptance (gap-05): Stripe down → the card renders the cached figures and the reason.

Covers: not connected; active with the last-30-day volume (payments into Stripe Clearing), the
pending payout (clearing balance), failed payments (the P-02 counter seam) and the last webhook;
building the card makes no Stripe call; the background check refreshes the status (a restriction
found by it is notified like a webhook) and, when Stripe doesn't answer, marks the account
unreachable since the first failure with a reason and an incident reference kept through the
outage — the card then says "Stripe unreachable since hh:mm, retrying." with the same figures —
and clears it when Stripe answers again; a refusal is not an outage; the beat schedule runs the
check every 5 minutes.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pytest
from django.conf import settings
from django.test import override_settings
from django.utils import timezone

from numo9.payments import health
from numo9.payments.errors import GatewayError
from numo9.payments.events import record_event
from numo9.payments.health import health_card, ping, ping_gateways
from numo9.payments.models import PaymentGatewayAccount
from numo9.payments.tasks import ping_gateways_task
from tests.payments_helpers import (
    FAKE_PATH,
    FakeConnectGateway,
    charge_into_clearing,
    connect_event,
    connected_books,
    owned_org,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    made = connected_books()
    today = timezone.localdate()
    charge_into_clearing(made, "1017.00", today - dt.timedelta(days=2))
    charge_into_clearing(made, "500.00", today - dt.timedelta(days=10))
    charge_into_clearing(made, "99.00", today - dt.timedelta(days=45))  # outside 30 days
    record_event(connect_event("charge.succeeded", {}, account=made["gateway"].stripe_account_id))
    return made


def test_not_connected() -> None:
    org, _owner = owned_org()
    assert health_card(org) == {
        "state": "not_connected",
        "figures": None,
        "banner": None,
        "unreachable": None,
    }


def test_active_card_from_local_tables_without_calling_stripe(books: dict[str, Any]) -> None:
    health.FAILED_COUNTERS.append(lambda gateway, since: 1)
    try:
        FakeConnectGateway.calls.clear()
        card = health_card(books["org"])
    finally:
        health.FAILED_COUNTERS.pop()
    assert FakeConnectGateway.calls == []  # never calls Stripe on render
    assert card["state"] == "active" and card["banner"] is None and card["unreachable"] is None
    figures = card["figures"]
    assert figures["volume_30_days"] == {"count": 2, "amount": "1517.00"}
    assert figures["pending_payout"] == "1616.00"
    assert figures["failed_30_days"] == 1 and figures["currency"] == "CAD"
    assert figures["last_webhook_at"] is not None


@pytest.mark.gap("gap-05")
def test_gap_05_stripe_down_card_renders_cached_figures_and_reason(books: dict[str, Any]) -> None:
    before = health_card(books["org"])["figures"]
    FakeConnectGateway.unreachable = True
    assert ping_gateways() == {"ok": 0, "unreachable": 1, "refused": 0}
    gateway = PaymentGatewayAccount.objects.get(pk=books["gateway"].pk)
    since, incident = gateway.unreachable_since, gateway.incident_id
    assert since is not None and incident.startswith("INC-") and len(incident) == 8
    assert gateway.unreachable_reason == "Could not connect to Stripe"
    FakeConnectGateway.calls.clear()
    card = health_card(books["org"])
    assert FakeConnectGateway.calls == []
    assert card["state"] == "unreachable"
    hhmm = timezone.localtime(since).strftime("%H:%M")
    assert card["unreachable"]["message"] == f"Stripe unreachable since {hhmm}, retrying."
    assert card["unreachable"]["incident_id"] == incident
    assert card["figures"]["volume_30_days"] == before["volume_30_days"]
    assert card["figures"]["pending_payout"] == before["pending_payout"]
    # still down five minutes later: same since, same incident
    assert ping(gateway) == "unreachable"
    gateway.refresh_from_db()
    assert (gateway.unreachable_since, gateway.incident_id) == (since, incident)
    # back: cleared
    FakeConnectGateway.unreachable = False
    assert ping(gateway) == "ok"
    gateway.refresh_from_db()
    assert gateway.unreachable_since is None and gateway.incident_id == ""
    assert health_card(books["org"])["state"] == "active"


def test_the_check_refreshes_status_and_notifies_a_restriction(books: dict[str, Any]) -> None:
    gateway = books["gateway"]
    FakeConnectGateway.set_account("account_restricted", gateway.stripe_account_id)
    assert ping_gateways_task() == {"ok": 1, "unreachable": 0, "refused": 0}
    gateway.refresh_from_db()
    assert gateway.status == "restricted" and gateway.restricted_notified_at is not None
    assert gateway.last_ping_at is not None
    card = health_card(books["org"])
    assert card["state"] == "restricted" and card["banner"]["level"] == "warning"


def test_a_refusal_is_not_an_outage(books: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(self: Any, account: str) -> dict[str, Any]:
        raise GatewayError("No such account")

    monkeypatch.setattr(FakeConnectGateway, "retrieve_account", refuse)
    assert ping(books["gateway"]) == "refused"
    books["gateway"].refresh_from_db()
    assert books["gateway"].unreachable_since is None


def test_the_check_is_scheduled_every_five_minutes() -> None:
    entry = settings.CELERY_BEAT_SCHEDULE["numo9.payments.ping_gateways"]
    assert entry["task"] == "numo9.payments.ping_gateways"
    assert str(entry["schedule"]._orig_minute) == "*/5"
