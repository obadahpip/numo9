"""W-01-T23 — the webhook delivery worker against a webhook sink: committed outbox events fan out
to subscribed endpoints, every request carries ``Numo9-Signature: t=…,v1=…`` that verifies with
the published algorithm (``verify``), ``Numo9-Event-Id``, a 10 s timeout; failures are recorded
and retried with exponential backoff until 72 h after the event; deliveries go oldest first per
endpoint. One test goes through the real ``requests`` transport to a local HTTP server."""

from __future__ import annotations

import datetime as dt
import http.server
import json
import threading
from collections.abc import Iterator
from typing import Any

import pytest
from django.db import transaction
from django.test import override_settings

from numo9.jobs.models import OutboxEvent
from numo9.public_api import delivery
from numo9.public_api.delivery import (
    TIMEOUT_SECONDS,
    Outcome,
    deliver_due,
    encode,
    fan_out,
    http_transport,
    signature_header,
    verify,
)
from numo9.public_api.events import publish
from numo9.public_api.models import DeliveryStatus, WebhookDelivery, WebhookEndpoint
from numo9.public_api.webhooks import create_endpoint
from numo9.tenancy.context import org_context
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db

T0 = dt.datetime(2026, 11, 2, 15, 0, tzinfo=dt.UTC)


class Sink:
    """A webhook consumer: records requests, answers the queued statuses (default 200)."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.statuses: list[int | None] = []

    def __call__(self, url: str, body: bytes, headers: dict[str, str], timeout: float) -> Outcome:
        self.requests.append({"url": url, "body": body, "headers": headers, "timeout": timeout})
        status = self.statuses.pop(0) if self.statuses else 200
        if status is None:
            return Outcome(None, error="No response within 10 s.")
        return Outcome(status, body='{"ok":true}' if status < 300 else "x" * 5000)


@pytest.fixture
def sink(monkeypatch: pytest.MonkeyPatch) -> Sink:
    found = Sink()
    monkeypatch.setattr(delivery, "TRANSPORT", [found])
    return found


@pytest.fixture
def org() -> Any:
    return org_and_owner()[0]


def endpoint(org: Any, events: list[str], url: str = "https://erp.example.com/hooks") -> Any:
    made = create_endpoint(org, url=url, events=events)
    with org_context(org):  # created before the events of the tests
        WebhookEndpoint._base_manager.filter(pk=made.pk).update(
            created_at=T0 - dt.timedelta(days=1)
        )
        made.refresh_from_db()
    return made


def event(org: Any, kind: str, n: int, at: dt.datetime = T0) -> OutboxEvent:
    with org_context(org), transaction.atomic():
        made: OutboxEvent = publish(
            org,
            kind,
            key=f"{kind}:{n}",
            aggregate=("sales.invoice", f"inv-{n}"),
            payload={"invoice": f"inv-{n}", "total": "1130.00"},
            occurred_at=at,
        )
    return made


def deliveries(org: Any, **filters: Any) -> list[WebhookDelivery]:
    with org_context(org):
        return list(WebhookDelivery.objects.filter(**filters).order_by("scheduled_at", "pk"))


def test_signed_delivery_verifies_with_the_published_algorithm(org: Any, sink: Sink) -> None:
    hook = endpoint(org, ["invoice.posted", "invoice.revised"])
    endpoint(org, ["bill.approved"], url="https://other.example.com/x")  # not subscribed
    stored = event(org, "invoice.posted", 1)
    assert fan_out(now=T0) == 1
    assert deliver_due(org, now=T0) == 1
    (request,) = sink.requests
    headers, body = request["headers"], request["body"]
    assert request["url"] == hook.url and request["timeout"] == TIMEOUT_SECONDS == 10
    assert headers["Numo9-Event-Id"] == str(stored.public_id)
    assert headers["Numo9-Event-Type"] == "invoice.posted"
    assert headers["Numo9-Signature"].startswith(f"t={int(T0.timestamp())},v1=")
    assert verify(headers["Numo9-Signature"], body, hook.secret, now=T0.timestamp())
    assert not verify(headers["Numo9-Signature"], body, "whsec_wrong", now=T0.timestamp())
    assert not verify(headers["Numo9-Signature"], body + b" ", hook.secret, now=T0.timestamp())
    # replay protection: the same request 6 minutes later is refused by the consumer
    assert not verify(headers["Numo9-Signature"], body, hook.secret, now=T0.timestamp() + 360)
    envelope = json.loads(body)
    assert envelope["id"] == str(stored.public_id)
    assert envelope["type"] == "invoice.posted" and envelope["api_version"] == "1"
    assert envelope["organisation"] == {"id": str(org.public_id)}
    assert envelope["data"]["total"] == "1130.00"
    (row,) = deliveries(org)
    assert row.status == DeliveryStatus.SUCCEEDED and row.status_code == 200
    assert row.latency_ms is not None and row.response_excerpt == '{"ok":true}'
    with org_context(org):
        stored.refresh_from_db()
    assert stored.dispatched_at is not None
    assert fan_out(now=T0) == 0  # dispatched once


def test_failures_are_recorded_and_retried_with_backoff_until_72_hours(
    org: Any, sink: Sink
) -> None:
    endpoint(org, ["invoice.posted"])
    event(org, "invoice.posted", 1)
    fan_out(now=T0)
    sink.statuses = [500] * 50
    now = T0
    while True:
        due = deliveries(org, status=DeliveryStatus.PENDING)
        if not due:
            break
        now = due[0].scheduled_at
        assert deliver_due(org, now=now) == 1
    rows = deliveries(org)
    gaps = [(b.scheduled_at - a.scheduled_at) for a, b in zip(rows, rows[1:], strict=False)]
    minutes = [int(g.total_seconds() // 60) for g in gaps]
    assert minutes[:6] == [1, 5, 30, 120, 360, 720]
    assert all(m == 720 for m in minutes[6:])
    assert rows[-1].scheduled_at <= T0 + dt.timedelta(hours=72)
    assert [r.attempt for r in rows] == list(range(1, len(rows) + 1))
    assert all(r.status == DeliveryStatus.FAILED for r in rows[:-1])
    assert rows[-1].status == DeliveryStatus.ABANDONED
    assert all(r.status_code == 500 and len(r.response_excerpt) == 2048 for r in rows)
    assert len({r.event_id for r in rows}) == 1  # every retry carries the same event id
    with org_context(org):
        hook = WebhookEndpoint.objects.get()
    assert hook.failure_count == len(rows) and hook.failing_since == T0


def test_timeout_then_success_resets_health(org: Any, sink: Sink) -> None:
    endpoint(org, ["invoice.posted"])
    event(org, "invoice.posted", 1)
    fan_out(now=T0)
    sink.statuses = [None, 204]
    deliver_due(org, now=T0)
    (failed, retry) = deliveries(org)
    assert failed.status == DeliveryStatus.FAILED and failed.error.startswith("No response")
    assert retry.scheduled_at == T0 + dt.timedelta(minutes=1)
    assert deliver_due(org, now=T0 + dt.timedelta(seconds=30)) == 0  # not due yet
    deliver_due(org, now=T0 + dt.timedelta(minutes=1))
    with org_context(org):
        hook = WebhookEndpoint.objects.get()
    assert hook.failure_count == 0 and hook.failing_since is None
    assert hook.last_success_at == T0 + dt.timedelta(minutes=1)


def test_oldest_event_first_per_endpoint(org: Any, sink: Sink) -> None:
    endpoint(org, ["invoice.posted"])
    for n, minutes in ((3, 2), (1, 0), (2, 1)):
        event(org, "invoice.posted", n, at=T0 + dt.timedelta(minutes=minutes))
    fan_out(now=T0 + dt.timedelta(minutes=5))
    assert deliver_due(org, now=T0 + dt.timedelta(minutes=5)) == 3
    order = [json.loads(r["body"])["data"]["invoice"] for r in sink.requests]
    assert order == ["inv-1", "inv-2", "inv-3"]


def test_internal_outbox_events_are_not_sent(org: Any, sink: Sink) -> None:
    from numo9.jobs.outbox import emit

    endpoint(org, ["invoice.posted"])
    with org_context(org), transaction.atomic():
        internal = emit(
            org,
            "payroll.remittance.deadline",
            key="deadline:1",
            aggregate=("remittances.remittance", "1"),
            payload={},
        )
    assert fan_out(now=T0) == 0
    with org_context(org):
        internal.refresh_from_db()
    assert internal.dispatched_at is None  # left to its own consumers


def test_tenant_isolation_of_fan_out(org: Any, sink: Sink) -> None:
    other, _ = org_and_owner("Harbour Café", "sam@harbour.ca")
    endpoint(other, ["invoice.posted"], url="https://harbour.example.com/h")
    event(org, "invoice.posted", 1)
    assert fan_out(now=T0) == 0
    assert deliveries(other) == []


# ---- the real HTTP transport against a local sink ------------------------------------------


class _Handler(http.server.BaseHTTPRequestHandler):
    received: list[tuple[dict[str, str], bytes]] = []

    def do_POST(self) -> None:  # noqa: N802 — http.server API
        length = int(self.headers["Content-Length"])
        _Handler.received.append((dict(self.headers), self.rfile.read(length)))
        self.send_response(202)
        self.end_headers()
        self.wfile.write(b"accepted")

    def log_message(self, *args: Any) -> None:
        return


@pytest.fixture
def local_sink() -> Iterator[str]:
    _Handler.received = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/hooks"
    server.shutdown()


def test_http_transport_posts_signed_body(local_sink: str) -> None:
    body = encode({"id": "e1", "type": "webhook.test", "data": {}})
    header = signature_header(["whsec_abc"], int(T0.timestamp()), body)
    with override_settings(NUMO9_WEBHOOKS_ALLOW_PRIVATE=True):
        outcome = http_transport(
            local_sink, body, {"Numo9-Signature": header, "Content-Type": "application/json"}, 10
        )
    assert outcome.ok and outcome.status_code == 202 and outcome.body == "accepted"
    ((headers, received),) = _Handler.received
    assert received == body
    assert verify(headers["Numo9-Signature"], received, "whsec_abc", now=T0.timestamp())


def test_http_transport_refuses_private_resolution(local_sink: str) -> None:
    outcome = http_transport(local_sink, b"{}", {}, 10)
    assert not outcome.ok and "private" in outcome.error
    assert _Handler.received == []
