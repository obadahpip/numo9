"""W-01-T26 — webhook replay is idempotent for consumers: our redelivery (and every automatic
retry) carries the **same** event id in ``Numo9-Event-Id`` and in the envelope, so the reference
consumer of the docs — verify the signature, refuse timestamps older than 5 minutes, deduplicate
on the event id — applies each event once; a captured request replayed later is refused."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import pytest
from django.core.exceptions import ValidationError

from numo9.public_api import delivery
from numo9.public_api.delivery import deliver_due, fan_out, verify
from numo9.public_api.health import disable
from numo9.public_api.models import DeliveryStatus
from numo9.public_api.webhooks import redeliver
from tests.public_api_helpers import org_and_owner
from tests.test_public_api_webhook_delivery import T0, Sink, deliveries, endpoint, event

pytestmark = pytest.mark.django_db


class DedupingConsumer:
    """The consumer pattern of docs/api/webhooks.md."""

    def __init__(self, secret: str) -> None:
        self.secret = secret
        self.seen: set[str] = set()
        self.applied: list[str] = []

    def receive(self, headers: dict[str, str], body: bytes, now: float) -> int:
        if not verify(headers.get("Numo9-Signature", ""), body, self.secret, now=now):
            return 400
        event_id = json.loads(body)["id"]
        if event_id in self.seen:
            return 200  # already processed: acknowledge, do nothing
        self.seen.add(event_id)
        self.applied.append(event_id)
        return 200


@pytest.fixture
def sink(monkeypatch: pytest.MonkeyPatch) -> Sink:
    found = Sink()
    monkeypatch.setattr(delivery, "TRANSPORT", [found])
    return found


def test_redelivery_keeps_event_id_and_consumer_applies_once(sink: Sink) -> None:
    org, owner = org_and_owner()
    hook = endpoint(org, ["invoice.revised"])
    stored = event(org, "invoice.revised", 1)
    fan_out(now=T0)
    deliver_due(org, now=T0)
    (first,) = deliveries(org)
    replay = redeliver(first, owner, now=T0 + dt.timedelta(minutes=10))
    assert replay.event_id == first.event_id == stored.public_id
    assert replay.manual and replay.attempt == 2 and replay.status == DeliveryStatus.SUCCEEDED
    ids = [r["headers"]["Numo9-Event-Id"] for r in sink.requests]
    bodies = [json.loads(r["body"])["id"] for r in sink.requests]
    assert ids == bodies == [str(stored.public_id)] * 2

    consumer = DedupingConsumer(hook.secret)
    stamps = [T0.timestamp(), (T0 + dt.timedelta(minutes=10)).timestamp()]
    codes = [
        consumer.receive(r["headers"], r["body"], now)
        for r, now in zip(sink.requests, stamps, strict=True)
    ]
    assert codes == [200, 200] and consumer.applied == [str(stored.public_id)]
    # a captured request replayed by an attacker an hour later is refused (5-minute tolerance)
    captured = sink.requests[0]
    assert consumer.receive(captured["headers"], captured["body"], T0.timestamp() + 3600) == 400


def test_automatic_retries_keep_the_event_id(sink: Sink) -> None:
    org, _ = org_and_owner()
    endpoint(org, ["invoice.posted"])
    stored = event(org, "invoice.posted", 1)
    fan_out(now=T0)
    sink.statuses = [500, 500, 200]
    for minutes in (0, 1, 6):
        deliver_due(org, now=T0 + dt.timedelta(minutes=minutes))
    assert {r["headers"]["Numo9-Event-Id"] for r in sink.requests} == {str(stored.public_id)}
    assert [r["headers"]["Numo9-Delivery-Attempt"] for r in sink.requests] == ["1", "2", "3"]


def test_redeliver_refused_on_disabled_endpoint(sink: Sink) -> None:
    org, owner = org_and_owner()
    hook = endpoint(org, ["invoice.posted"])
    event(org, "invoice.posted", 1)
    fan_out(now=T0)
    deliver_due(org, now=T0)
    (first,) = deliveries(org)
    disable(hook, "test", notify=False)
    with pytest.raises(ValidationError) as caught:
        redeliver(first, owner)
    assert caught.value.code == "public_api.webhook.disabled"


def test_consumer_rejects_unsigned(sink: Any) -> None:
    consumer = DedupingConsumer("whsec_x")
    assert consumer.receive({}, b'{"id":"e"}', T0.timestamp()) == 400
