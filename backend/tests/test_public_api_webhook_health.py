"""W-01-T24 — an endpoint failing continuously for 3 days is disabled, its owners and admins are
notified, and a disabled endpoint receives nothing; re-enabling resends the last 72 hours with
the same event ids."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.notifications.models import Notification
from numo9.public_api import delivery
from numo9.public_api.delivery import deliver_due, fan_out
from numo9.public_api.health import DISABLED_EVENT, enable
from numo9.public_api.models import DeliveryStatus, EndpointStatus, WebhookEndpoint
from numo9.tenancy.context import org_context
from tests.public_api_helpers import org_and_owner
from tests.test_public_api_webhook_delivery import T0, Sink, deliveries, endpoint, event

pytestmark = pytest.mark.django_db


@pytest.fixture
def sink(monkeypatch: pytest.MonkeyPatch) -> Sink:
    found = Sink()
    monkeypatch.setattr(delivery, "TRANSPORT", [found])
    return found


def fresh(org: Any) -> WebhookEndpoint:
    with org_context(org):
        found: WebhookEndpoint = WebhookEndpoint.objects.get()
    return found


def test_three_days_of_failures_disable_and_notify(sink: Sink) -> None:
    org, owner = org_and_owner()
    endpoint(org, ["invoice.posted"])
    sink.statuses = [503] * 100
    # a new event every 12 hours keeps the endpoint busy for more than 3 days
    for n in range(8):
        at = T0 + dt.timedelta(hours=12 * n)
        event(org, "invoice.posted", n, at=at)
        fan_out(now=at)
        deliver_due(org, now=at)
        if fresh(org).status == EndpointStatus.DISABLED:
            break
    hook = fresh(org)
    assert hook.status == EndpointStatus.DISABLED
    assert hook.disabled_at == T0 + dt.timedelta(hours=72)
    assert hook.disabled_reason
    with org_context(org):
        sent = list(Notification.objects.filter(recipient=owner))
    assert any(n.title_key == "notifications.public_api.disabled" for n in sent)
    assert DISABLED_EVENT == "public_api.webhook_disabled"
    assert all(
        r.status != DeliveryStatus.PENDING for r in deliveries(org)
    )  # scheduled retries abandoned

    # Disabled endpoint stops deliveries: a new event is not fanned out to it, nothing is sent.
    before = len(sink.requests)
    later = T0 + dt.timedelta(hours=80)
    event(org, "invoice.posted", 99, at=later)
    assert fan_out(now=later) == 0
    assert deliver_due(org, now=later + dt.timedelta(hours=1)) == 0
    assert len(sink.requests) == before


def test_success_resets_the_failure_clock(sink: Sink) -> None:
    org, _owner = org_and_owner()
    endpoint(org, ["invoice.posted"])
    sink.statuses = [500, 500, 200, *([500] * 20)]
    for n in range(7):
        at = T0 + dt.timedelta(hours=12 * n)
        event(org, "invoice.posted", n, at=at)
        fan_out(now=at)
        deliver_due(org, now=at)
    hook = fresh(org)
    assert hook.status == EndpointStatus.ACTIVE  # failing for 2.5 days only since the success


def test_reenable_resends_last_72_hours_with_same_event_ids(sink: Sink) -> None:
    org, _owner = org_and_owner()
    hook = endpoint(org, ["invoice.posted"])
    old = event(org, "invoice.posted", 1, at=T0)
    ok = event(org, "invoice.posted", 2, at=T0 + dt.timedelta(hours=30))
    missed = event(org, "invoice.posted", 3, at=T0 + dt.timedelta(hours=60))
    fan_out(now=T0 + dt.timedelta(hours=61))
    sink.statuses = [200, 200, 200]
    deliver_due(org, now=T0 + dt.timedelta(hours=61))  # all three delivered once…
    with org_context(org):  # …then pretend the third never got through and the endpoint died
        row = hook.deliveries.get(event_id=missed.public_id)
        row.status = DeliveryStatus.FAILED
        row.save(update_fields=["status"])
    from numo9.public_api.health import disable

    disable(fresh(org), "test", notify=False)
    now = T0 + dt.timedelta(hours=96)  # window: hour 24 → 96
    scheduled = enable(fresh(org), now=now)
    assert scheduled == 1  # event 1 is older than 72 h, event 2 was delivered
    sink.requests.clear()
    assert deliver_due(org, now=now) == 1
    (request,) = sink.requests
    assert request["headers"]["Numo9-Event-Id"] == str(missed.public_id)
    assert str(old.public_id) != str(ok.public_id)
    assert fresh(org).status == EndpointStatus.ACTIVE
