"""W-01-T25 — secret rotation keeps the previous secret valid for 24 hours (both signatures on
every delivery: a consumer verifying with either secret accepts it), then only the new one;
“Send test event” delivers a signed ``webhook.test`` at once, without retries."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import pytest

from numo9.public_api import delivery
from numo9.public_api.delivery import deliver_due, fan_out, verify
from numo9.public_api.models import DeliveryStatus
from numo9.public_api.webhooks import rotate_secret, send_test_event
from tests.public_api_helpers import org_and_owner
from tests.test_public_api_webhook_delivery import T0, Sink, deliveries, endpoint, event

pytestmark = pytest.mark.django_db


@pytest.fixture
def sink(monkeypatch: pytest.MonkeyPatch) -> Sink:
    found = Sink()
    monkeypatch.setattr(delivery, "TRANSPORT", [found])
    return found


def last(sink: Sink) -> tuple[str, bytes]:
    request: dict[str, Any] = sink.requests[-1]
    return request["headers"]["Numo9-Signature"], request["body"]


def test_both_secrets_valid_during_the_24_hour_window(sink: Sink) -> None:
    org, _ = org_and_owner()
    hook = endpoint(org, ["invoice.posted"])
    old = hook.secret
    new = rotate_secret(hook, now=T0)
    assert new != old and new.startswith("whsec_")

    event(org, "invoice.posted", 1, at=T0 + dt.timedelta(hours=1))
    fan_out(now=T0 + dt.timedelta(hours=1))
    deliver_due(org, now=T0 + dt.timedelta(hours=1))
    header, body = last(sink)
    stamp = (T0 + dt.timedelta(hours=1)).timestamp()
    assert header.count("v1=") == 2
    assert verify(header, body, old, now=stamp) and verify(header, body, new, now=stamp)

    later = T0 + dt.timedelta(hours=24, minutes=1)
    event(org, "invoice.posted", 2, at=later)
    fan_out(now=later)
    deliver_due(org, now=later)
    header, body = last(sink)
    assert header.count("v1=") == 1
    assert verify(header, body, new, now=later.timestamp())
    assert not verify(header, body, old, now=later.timestamp())


def test_send_test_event(sink: Sink) -> None:
    org, owner = org_and_owner()
    hook = endpoint(org, ["invoice.posted"])
    sink.statuses = [500]
    row = send_test_event(hook, owner, now=T0)
    assert row.manual and row.status == DeliveryStatus.FAILED and row.status_code == 500
    header, body = last(sink)
    payload = json.loads(body)
    assert payload["type"] == "webhook.test" and payload["data"]["endpoint"] == str(hook.public_id)
    assert verify(header, body, hook.secret, now=T0.timestamp())
    assert [d.pk for d in deliveries(org)] == [row.pk]  # a manual send is never retried
    assert fan_out(now=T0) == 0  # the test event is not fanned out again
    ok = send_test_event(hook, owner, now=T0)
    assert ok.status == DeliveryStatus.SUCCEEDED and ok.event_id != row.event_id
