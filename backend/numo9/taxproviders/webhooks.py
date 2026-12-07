"""Provider webhooks (P-06-T14) — a provider that pushes status changes posts them here.

``POST /api/v1/taxpayments/providers/<provider_key>/webhook`` — no session, no organisation in
the URL; only adapters with ``supports_webhooks`` accept events (404 otherwise).

1. **Signature** — header ``X-Numo9-Provider-Signature: t=<unix seconds>,v1=<hex>``: HMAC-SHA256
   with the provider's webhook secret (its encrypted ``ProviderAccount``, P-06-T18, else
   ``NUMO9_TAXPAY_WEBHOOK_SECRET_<KEY>`` from the environment; platform-level) over
   ``"<t>.<raw body>"``, compared in constant time; the timestamp must be within 5 minutes
   (``TOLERANCE``) so an old captured request can't be replayed later. A missing secret, a bad
   or stale signature → 403, nothing read.
2. **Event** — JSON ``{"id", "ref", "status", "confirmation_no"?, "failure_reason"?}`` (an
   adapter may override ``parse``); the payment is found by provider + reference
   (``TrackedPayment``; unknown → 404 so the provider sees it).
3. **Dedupe** — one ``ProviderWebhookEvent`` per provider + event id (unique in the database): a
   replay answers ``200 {"status": "duplicate"}`` and is **processed once**.
4. **Apply** — the raw status is normalised (P-06-T03; unknown → needs_review) and applied
   through the gateway (``service.apply_status``, source ``webhook``): listeners (G-09) are told,
   a final status never changes again. The call is logged (operation ``webhook``, body redacted).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any

from django.db import IntegrityError, transaction

from .interface import ProviderStatus, normalise

TOLERANCE = 300
HEADER = "X-Numo9-Provider-Signature"


class BadSignature(Exception):
    pass


class BadEvent(Exception):
    pass


@dataclass(frozen=True)
class WebhookEvent:
    event_id: str
    ref: str
    raw_status: str
    confirmation_no: str = ""
    failure_reason: str = ""


def secret_for(provider_key: str) -> str:
    """The provider's signing secret: its encrypted ProviderAccount, else the environment."""
    from .secrets import webhook_secret

    return webhook_secret(provider_key)


def sign(body: bytes, secret: str, timestamp: int | None = None) -> str:
    """The header value for ``body`` (providers' side; tests and the stub use it)."""
    moment = int(time.time()) if timestamp is None else timestamp
    digest = hmac.new(secret.encode(), f"{moment}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={moment},v1={digest}"


def verify(body: bytes, header: str, secret: str, *, now: float | None = None) -> None:
    if not secret:
        raise BadSignature("no webhook secret configured for this provider")
    parts = dict(item.split("=", 1) for item in (header or "").split(",") if "=" in item)
    try:
        moment = int(parts.get("t", ""))
    except ValueError as error:
        raise BadSignature("no timestamp") from error
    if abs((time.time() if now is None else now) - moment) > TOLERANCE:
        raise BadSignature("stale timestamp")
    expected = hmac.new(secret.encode(), f"{moment}.".encode() + body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, parts.get("v1", "")):
        raise BadSignature("signature mismatch")


def parse(body: bytes) -> WebhookEvent:
    try:
        data = json.loads(body or b"{}")
    except (ValueError, UnicodeDecodeError) as error:
        raise BadEvent("invalid JSON") from error
    if not isinstance(data, dict) or not data.get("id") or not data.get("ref"):
        raise BadEvent("an event needs an id and a ref")
    return WebhookEvent(
        str(data["id"])[:120],
        str(data["ref"])[:120],
        str(data.get("status", ""))[:40],
        str(data.get("confirmation_no") or "")[:40],
        str(data.get("failure_reason") or "")[:200],
    )


@dataclass(frozen=True)
class Handled:
    status: str  # "applied" | "unchanged" | "duplicate" | "unknown_payment"
    event: WebhookEvent | None = None


def handle(provider: Any, body: bytes) -> Handled:
    """Steps 2–4 of the module docstring for a body whose signature was verified."""
    from numo9.tenancy.context import org_context

    from . import calls, service
    from .models import ProviderWebhookEvent, TrackedPayment, WebhookOutcome

    event = parse(body)
    tracked = (
        TrackedPayment._base_manager.select_related("organisation")
        .filter(provider_key=provider.key, ref=event.ref, deleted_at__isnull=True)
        .first()
    )
    if tracked is None:
        return Handled("unknown_payment", event)
    organisation = tracked.organisation
    digest = hashlib.sha256(body).hexdigest()
    with org_context(organisation):
        if ProviderWebhookEvent.objects.filter(
            provider_key=provider.key, event_id=event.event_id
        ).exists():
            return Handled("duplicate", event)
        try:
            with transaction.atomic():
                record = ProviderWebhookEvent(
                    organisation=organisation,
                    provider_key=provider.key,
                    event_id=event.event_id,
                    ref=event.ref,
                    raw_status=event.raw_status,
                    body_sha256=digest,
                    outcome=WebhookOutcome.UNCHANGED,
                )
                record.save()
        except IntegrityError:  # the same event delivered twice at the same moment
            return Handled("duplicate", event)
        result = ProviderStatus(
            event.ref,
            normalise(provider.key, event.raw_status),
            event.raw_status,
            event.confirmation_no,
            event.failure_reason,
        )
        change = calls.call(
            provider,
            "webhook",
            lambda: service.apply_status(tracked, result, "webhook"),
            organisation=organisation,
            ref=event.ref,
            request=json.loads(body),
        )
        if change is not None:
            ProviderWebhookEvent.objects.filter(pk=record.pk).update(outcome=WebhookOutcome.APPLIED)
            return Handled("applied", event)
    return Handled("unchanged", event)
