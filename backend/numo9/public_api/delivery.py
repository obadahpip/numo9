"""Webhook delivery worker (W-01-T23, ADR-0019 § Webhooks).

**Fan-out.** ``fan_out()`` reads the outbox events of the catalogue that are not dispatched yet
(oldest first; internal outbox events such as ``payroll.remittance.deadline`` are left alone),
creates one ``pending`` ``WebhookDelivery`` (attempt 1, due now) for every active endpoint of the
event's organisation subscribed to its type and created before the event, and marks the event
dispatched — all in one transaction per event, so a crash never loses or doubles a fan-out.

**Delivery.** ``deliver_due()`` sends what is due, endpoint by endpoint: the endpoint row is
locked (``SKIP LOCKED``) for the attempt, so **at most one request is in flight per endpoint**
across workers, and its due deliveries go **oldest event first** (event ``occurred_at``, then
id). Each attempt:

- body = the envelope ``{"id", "type", "created", "api_version", "organisation": {"id"},
  "data"}`` as compact JSON (``envelope``); the id is the event's public id;
- headers ``Numo9-Signature: t=<unix>,v1=<hex HMAC-SHA256(secret, "<t>.<body>")>`` (one ``v1``
  per valid secret: two during a rotation, T25), ``Numo9-Event-Id``, ``Numo9-Event-Type``,
  ``Numo9-Delivery-Attempt``, ``User-Agent: Numo9-Webhooks/1``;
- POST with a **10 s** timeout and no redirects; any 2xx = delivered; anything else (status,
  timeout, connection error, refused address) = failed;
- recorded on the row: status code, latency, first 2 kB of the response, error;
- a failure schedules the next attempt as a new row after the backoff ``BACKOFF`` (1 min, 5 min,
  30 min, 2 h, 6 h, 12 h, then every 12 h) as long as it falls within **72 h** of the event;
  after that the last attempt is ``abandoned``. The endpoint's ``failure_count`` /
  ``failing_since`` / ``last_success_at`` track its health (T24 disables it after 3 days).

``verify(header, body, secret)`` is the published verification algorithm (the developer portal's
snippets do exactly this): recompute the HMAC over ``"<t>.<raw body>"``, compare in constant time
with any ``v1``, reject timestamps more than 5 minutes away (replay protection).

The HTTP transport is ``http_transport`` (``requests``; it resolves the host and refuses private
addresses again before connecting — DNS rebinding); tests replace ``TRANSPORT`` with a sink.
Before each attempt the ``SEND_GUARDS`` decide send / pause / drop (W-02-T10: a companion-app
installation's endpoint pauses while it is suspended and drops in-flight deliveries once it is
uninstalled — the status is checked at send time). Delivery runs in the Celery beat job
``numo9.public_api.webhooks`` every minute
(``tasks.relay_webhooks``), per organisation in its tenant context (row-level security).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from numo9.tenancy.context import org_context

from .events import SUBSCRIBABLE
from .models import DeliveryStatus, EndpointStatus, WebhookDelivery, WebhookEndpoint
from .webhooks import allow_private, private_ip

API_VERSION = "1"
TIMEOUT_SECONDS = 10
TOLERANCE_SECONDS = 300
RETRY_WINDOW = timedelta(hours=72)
EXCERPT_CHARS = 2048
BACKOFF: tuple[timedelta, ...] = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=30),
    timedelta(hours=2),
    timedelta(hours=6),
    timedelta(hours=12),
)
USER_AGENT = "Numo9-Webhooks/1"


# ---- envelope and signature --------------------------------------------------------------------


def envelope(event: Any, event_type: str | None = None, data: Any = None) -> dict[str, Any]:
    return {
        "id": str(event.public_id),
        "type": event_type or event.event_type,
        "created": event.occurred_at.astimezone(dt.UTC).isoformat().replace("+00:00", "Z"),
        "api_version": API_VERSION,
        "organisation": {"id": str(event.organisation.public_id)},
        "data": event.payload if data is None else data,
    }


def encode(body: dict[str, Any]) -> bytes:
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False, sort_keys=True).encode()


def signature(secret: str, timestamp: int, body: bytes) -> str:
    message = str(timestamp).encode() + b"." + body
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def signature_header(secrets_: list[str], timestamp: int, body: bytes) -> str:
    return ",".join([f"t={timestamp}", *(f"v1={signature(s, timestamp, body)}" for s in secrets_)])


def verify(
    header: str, body: bytes, secret: str, *, tolerance: int = TOLERANCE_SECONDS, now: Any = None
) -> bool:
    """The published verification (module docstring)."""
    stamp: int | None = None
    candidates: list[str] = []
    for part in (header or "").split(","):
        key, _, value = part.strip().partition("=")
        if key == "t" and value.isdigit():
            stamp = int(value)
        elif key == "v1":
            candidates.append(value)
    if stamp is None or not candidates:
        return False
    current = int(now if now is not None else time.time())
    if abs(current - stamp) > tolerance:
        return False
    expected = signature(secret, stamp, body)
    return any(hmac.compare_digest(expected, c) for c in candidates)


# ---- transport ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Outcome:
    status_code: int | None
    body: str = ""
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.status_code is not None and 200 <= self.status_code < 300


Transport = Callable[[str, bytes, dict[str, str], float], Outcome]


def resolves_private(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False  # the request itself fails and is recorded
    return any(private_ip(str(info[4][0])) for info in infos)


def http_transport(url: str, body: bytes, headers: dict[str, str], timeout: float) -> Outcome:
    import requests

    if not allow_private() and resolves_private(url):
        return Outcome(None, error="The address resolves inside a private network.")
    try:
        response = requests.post(
            url, data=body, headers=headers, timeout=timeout, allow_redirects=False, stream=True
        )
    except requests.Timeout:
        return Outcome(None, error=f"No response within {int(timeout)} s.")
    except requests.RequestException as error:
        return Outcome(None, error=f"{type(error).__name__}: {error}"[:300])
    try:
        raw = response.raw.read(EXCERPT_CHARS * 4, decode_content=True) or b""
    except Exception:  # noqa: BLE001 — the status is what matters
        raw = b""
    finally:
        response.close()
    return Outcome(response.status_code, raw.decode("utf-8", "replace")[:EXCERPT_CHARS])


#: ``hook(endpoint, now)`` after every recorded attempt, in its transaction (T24 health).
AFTER_ATTEMPT: list[Callable[[WebhookEndpoint, Any], None]] = []

#: ``guard(endpoint) -> "send" | "pause" | "drop"`` before each attempt (W-02-T10: endpoints of a
#: companion-app installation pause while it is suspended and drop once it is uninstalled).
SEND_GUARDS: list[Callable[[WebhookEndpoint], str]] = []


def send_verdict(endpoint: WebhookEndpoint) -> str:
    for guard in SEND_GUARDS:
        verdict = guard(endpoint)
        if verdict != "send":
            return verdict
    return "send"


#: Replaced in tests by a webhook sink.
TRANSPORT: list[Transport] = [http_transport]


# ---- fan-out -----------------------------------------------------------------------------------


def fan_out(limit: int = 500, now: Any = None) -> int:
    """Create the deliveries of undispatched catalogue events (module docstring)."""
    from numo9.jobs.models import OutboxEvent

    now = now or timezone.now()
    created = 0
    ids = list(
        OutboxEvent._base_manager.filter(dispatched_at__isnull=True, event_type__in=SUBSCRIBABLE)
        .order_by("occurred_at", "pk")
        .values_list("pk", flat=True)[:limit]
    )
    for pk in ids:
        with transaction.atomic():
            event = (
                OutboxEvent._base_manager.select_for_update(skip_locked=True)
                .select_related("organisation")
                .filter(pk=pk, dispatched_at__isnull=True)
                .first()
            )
            if event is None:
                continue
            with org_context(event.organisation):
                endpoints = WebhookEndpoint.objects.filter(
                    status=EndpointStatus.ACTIVE,
                    deleted_at__isnull=True,
                    events__contains=[event.event_type],
                    created_at__lte=event.occurred_at,
                )
                rows = [
                    WebhookDelivery(
                        organisation=event.organisation,
                        endpoint=endpoint,
                        outbox_event=event,
                        event_id=event.public_id,
                        event_type=event.event_type,
                        scheduled_at=now,
                    )
                    for endpoint in endpoints
                ]
                WebhookDelivery.objects.bulk_create(rows)
            created += len(rows)
            OutboxEvent._base_manager.filter(pk=event.pk).update(
                dispatched_at=now, attempts=event.attempts + 1
            )
    return created


# ---- delivery ----------------------------------------------------------------------------------


def next_delay(attempt: int) -> timedelta:
    """Delay after failed attempt number ``attempt`` (1-based)."""
    return BACKOFF[min(attempt, len(BACKOFF)) - 1]


def request_of(
    delivery: WebhookDelivery, endpoint: WebhookEndpoint, now: Any
) -> tuple[bytes, dict[str, str]]:
    event = delivery.outbox_event
    if event is None:  # pragma: no cover — the FK cascades
        raise ValueError("delivery without event")
    body = encode(envelope(event))
    stamp = int(now.timestamp())
    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
        "Numo9-Signature": signature_header(endpoint.signing_secrets(now), stamp, body),
        "Numo9-Event-Id": str(delivery.event_id),
        "Numo9-Event-Type": delivery.event_type,
        "Numo9-Delivery-Attempt": str(delivery.attempt),
    }
    return body, headers


def attempt(delivery: WebhookDelivery, endpoint: WebhookEndpoint, now: Any = None) -> Outcome:
    """Send one delivery and record it (call with the endpoint row locked)."""
    now = now or timezone.now()
    body, headers = request_of(delivery, endpoint, now)
    started = time.monotonic()
    outcome = TRANSPORT[0](endpoint.url, body, headers, TIMEOUT_SECONDS)
    latency = int((time.monotonic() - started) * 1000)
    delivery.attempted_at = now
    delivery.status_code = outcome.status_code
    delivery.latency_ms = latency
    delivery.response_excerpt = (outcome.body or "")[:EXCERPT_CHARS]
    delivery.error = (outcome.error or "")[:300]
    # A person's test send or redelivery doesn't move the endpoint's health clock either way.
    automatic = not delivery.manual
    if outcome.ok:
        delivery.status = DeliveryStatus.SUCCEEDED
        if automatic:
            endpoint.failure_count = 0
            endpoint.failing_since = None
            endpoint.last_success_at = now
    else:
        delivery.status = DeliveryStatus.FAILED
        if automatic:
            endpoint.failure_count += 1
            endpoint.failing_since = endpoint.failing_since or now
            _schedule_retry(delivery, now)
    delivery.save()
    endpoint.save(update_fields=["failure_count", "failing_since", "last_success_at", "updated_at"])
    for hook in AFTER_ATTEMPT:
        hook(endpoint, now)  # T24: 3 days of failures disable the endpoint
    return outcome


def _schedule_retry(delivery: WebhookDelivery, now: Any) -> None:
    event = delivery.outbox_event
    started = event.occurred_at if event is not None else delivery.scheduled_at
    due = now + next_delay(delivery.attempt)
    if due > started + RETRY_WINDOW:
        delivery.status = DeliveryStatus.ABANDONED
        return
    WebhookDelivery.objects.create(
        organisation=delivery.organisation,
        endpoint=delivery.endpoint,
        outbox_event=delivery.outbox_event,
        event_id=delivery.event_id,
        event_type=delivery.event_type,
        attempt=delivery.attempt + 1,
        scheduled_at=due,
    )


def _due(endpoint: WebhookEndpoint, now: Any) -> QuerySet[WebhookDelivery]:
    return WebhookDelivery.objects.filter(
        endpoint=endpoint, status=DeliveryStatus.PENDING, scheduled_at__lte=now
    )


def _next_due(endpoint: WebhookEndpoint, now: Any) -> WebhookDelivery | None:
    """The oldest due delivery (oldest event first) — one row, not the whole backlog: a
    backlog of thousands must not make every attempt read all of it (T36 load test)."""
    found: WebhookDelivery | None = (
        _due(endpoint, now)
        .select_related("outbox_event", "outbox_event__organisation")
        .order_by("outbox_event__occurred_at", "outbox_event_id", "attempt", "pk")
        .first()
    )
    return found


def deliver_endpoint(endpoint_pk: int, now: Any = None, limit: int = 100) -> int:
    """Send the endpoint's due deliveries oldest first, one at a time (row lock)."""
    sent = 0
    for _ in range(limit):
        current = now or timezone.now()
        with transaction.atomic():
            endpoint = (
                WebhookEndpoint.objects.select_for_update(skip_locked=True)
                .filter(pk=endpoint_pk)
                .first()
            )
            if endpoint is None:
                return sent  # another worker holds it (one in flight per endpoint)
            if not endpoint.is_active:
                _due(endpoint, current).update(
                    status=DeliveryStatus.ABANDONED, error="Endpoint disabled."
                )
                return sent
            verdict = send_verdict(endpoint)
            if verdict == "drop":
                _due(endpoint, current).update(
                    status=DeliveryStatus.ABANDONED, error="The app was uninstalled."
                )
                return sent
            if verdict == "pause":
                return sent  # kept pending: sent when the installation is resumed
            row = _next_due(endpoint, current)
            if row is None:
                return sent
            attempt(row, endpoint, current)
            sent += 1
    return sent


def deliver_due(organisation: Any, now: Any = None) -> int:
    with org_context(organisation):
        endpoints = list(
            WebhookDelivery.objects.filter(
                status=DeliveryStatus.PENDING, scheduled_at__lte=now or timezone.now()
            )
            .values_list("endpoint_id", flat=True)
            .distinct()
        )
        return sum(deliver_endpoint(pk, now) for pk in endpoints)


def relay(now: Any = None) -> dict[str, int]:
    """Beat job body: fan out, then deliver for every organisation (tenant context each)."""
    from numo9.tenancy.models import Organisation

    created = fan_out(now=now)
    sent = 0
    for organisation in Organisation.objects.order_by("pk").iterator():
        sent += deliver_due(organisation, now)
    return {"deliveries_created": created, "attempts": sent}
