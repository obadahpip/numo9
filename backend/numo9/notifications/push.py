"""Push notifications to the Numo9 app (X-02-T43 payload; Y-01-T26 channel, sending, receipts).

**Payload** — ``push_payload(notification)`` → ``{"title", "body", "lang", "link", "tag"}``. The
texts are rendered from the notification registry (``texts.render``) in the recipient's language
(``User.locale``), never the sender's, and cut to what lock screens show (title 65, body 178
characters, with "…"); ``tests/test_notifications_fr.py`` checks it in French.

**Lock-screen privacy** — a push is read on a locked phone, so by default it carries **no
amounts**: money parameters of the message (``amount``, ``total``…) are replaced by "•••" and
any amount left in the text (``$1,234.50``, ``1 234,50 $``) is masked too. A person may choose to
see amounts (``MobilePreferences.show_amounts``, ``PATCH /api/v1/mobile/preferences``).

**Channel** — ``PushChannel`` (``push``) is a channel of the notification service (A-07-T02):
every event that goes in the app also goes to the person's phones — when they have a signed-in
device with a push token and their preference for the category allows push
(``NotificationPreference.push``; per category, per organisation; security always). One
``PushMessage`` per device is queued and sent after the surrounding transaction commits, so a
rolled-back event never buzzes a phone.

**Sending** — ``send_push`` (Celery, ``high`` queue) posts the queued messages to the Expo Push API
(``NUMO9_EXPO_PUSH_URL``, batches of 100) with ``requests`` (no Expo SDK): each gets Expo's ticket
id (``sent``) or its error (``failed``); ``DeviceNotRegistered`` removes the device's push token
at once. The rendered text is cleared from the row once sent.

**Receipts** — ``check_push_receipts`` (platform job, A-08; beat every 15 minutes) asks Expo for
the receipts of tickets older than 15 minutes (``NUMO9_EXPO_RECEIPTS_URL``, batches of 1000):
``delivered`` / ``undelivered``; a ``DeviceNotRegistered`` receipt marks the device's push token
revoked (``push_token_revoked_at``) — the device stays signed in, it just gets no more pushes
until the app registers a new token. Tickets nobody answered for 24 hours are closed.

**Test push** — ``send_test_push(device)`` (the platform console, ``POST
/api/v1/platform/mobile/test-push``) sends a fixed, amount-free message to one device.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping
from datetime import timedelta
from typing import Any

import requests
from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.i18n.locale import DEFAULT, normalise_locale
from numo9.jobs.queues import HIGH, IO
from numo9.jobs.runtime import platform_job

from .channels import Delivery, register_channel
from .events import PUSH
from .texts import render

logger = logging.getLogger("numo9.notifications.push")

TITLE_MAX = 65
BODY_MAX = 178
MASK = "•••"
SEND_BATCH = 100
RECEIPT_BATCH = 1000
RECEIPT_AFTER = timedelta(minutes=15)
RECEIPT_GIVE_UP = timedelta(hours=24)
SEND_TASK = "numo9.notifications.send_push"
RECEIPTS_JOB = "numo9.notifications.check_push_receipts"
NOT_REGISTERED = "DeviceNotRegistered"

#: Message parameters that hold money (masked on the lock screen by default).
MONEY_PARAM = re.compile(
    r"(amount|total|balance|owing|paid|price|limit|projected|over|cost|net|gross|value|fee)",
    re.IGNORECASE,
)
#: Amounts written in the text: "$1,234.50", "-$5", "1 234,50 $", "CAD 99.00".
MONEY_TEXT = re.compile(
    r"[-−]?\$\s?\d(?:[\d,.\u00a0\u202f ]*\d)?"
    r"|\d(?:[\d,.\u00a0\u202f ]*\d)?\s?\$"
    r"|\b(?:CAD|USD|EUR|GBP)\s?\d[\d,.]*"
)


def _cut(text: str, limit: int) -> str:
    text = " ".join(text.split(" "))
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def mask_amounts(text: str) -> str:
    return MONEY_TEXT.sub(MASK, text)


def private_params(params: Mapping[str, Any]) -> dict[str, Any]:
    """``params`` with money parameters replaced by the mask."""
    return {k: (MASK if MONEY_PARAM.search(str(k)) else v) for k, v in params.items()}


def push_payload(
    notification: Any, language: str | None = None, *, show_amounts: bool = True
) -> dict[str, Any]:
    recipient = getattr(notification, "recipient", None)
    lang = normalise_locale(language or getattr(recipient, "locale", None)) or DEFAULT
    params = dict(notification.body_params or {})
    if not show_amounts:
        params = private_params(params)
    title, body = render(notification.title_key, params, lang)
    if not show_amounts:
        title, body = mask_amounts(title), mask_amounts(body)
    return {
        "title": _cut(title, TITLE_MAX),
        "body": _cut(body, BODY_MAX),
        "lang": lang,
        "link": notification.link or "",
        "tag": str(notification.public_id),
    }


# ---- devices and preferences --------------------------------------------------------------------


def push_devices(user: Any) -> Any:
    from numo9.mobile.models import MobileDevice

    return MobileDevice.objects.filter(
        user=user, revoked_at__isnull=True, push_token_revoked_at__isnull=True
    ).exclude(push_token="")


def has_push_device(user: Any) -> bool:
    return bool(push_devices(user).exists())


def shows_amounts(user: Any) -> bool:
    from numo9.mobile.models import MobilePreferences

    return bool(
        MobilePreferences.objects.filter(user=user).values_list("show_amounts", flat=True).first()
    )


# ---- the channel (A-07-T02) ---------------------------------------------------------------------


class _Rendered:
    """What ``push_payload`` needs from a notification, for a delivery not stored in the app."""

    def __init__(self, delivery: Delivery) -> None:
        import uuid

        self.recipient = delivery.recipient
        self.title_key = delivery.event.title_key
        self.body_params = delivery.params
        self.link = delivery.link
        self.public_id = uuid.uuid4()


def queue(devices: Iterable[Any], kind: str, payload: dict[str, Any]) -> list[int]:
    """One ``PushMessage`` per device, sent after the transaction commits."""
    from numo9.mobile.models import PushMessage

    rows = [PushMessage.objects.create(device=d, kind=kind, payload=payload) for d in devices]
    ids = [row.pk for row in rows]
    if ids:
        transaction.on_commit(lambda: send_push.apply_async(args=[ids]))
    return ids


class PushChannel:
    name = PUSH

    def deliver(self, delivery: Delivery) -> list[int]:
        devices = list(push_devices(delivery.recipient))
        if not devices:
            return []
        payload = push_payload(
            _Rendered(delivery),
            delivery.language,
            show_amounts=shows_amounts(delivery.recipient),
        )
        payload["event"] = delivery.event.key
        payload["organisation"] = str(delivery.organisation.public_id)
        return queue(devices, delivery.event.key, payload)


register_channel(PushChannel())


# ---- Expo Push API (no SDK: requests) -----------------------------------------------------------


class ExpoError(Exception):
    """Expo could not be reached or answered with an error for the whole request."""


def _headers() -> dict[str, str]:
    headers = {
        "Accept": "application/json",
        "Accept-Encoding": "gzip, deflate",
        "Content-Type": "application/json",
    }
    token = str(getattr(settings, "NUMO9_EXPO_ACCESS_TOKEN", "") or "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _post(url: str, body: Any) -> Any:
    try:
        response = requests.post(
            url, json=body, headers=_headers(), timeout=float(settings.NUMO9_EXPO_TIMEOUT)
        )
    except requests.RequestException as exc:
        raise ExpoError(f"{type(exc).__name__}: {exc}") from exc
    if response.status_code >= 400:
        raise ExpoError(f"HTTP {response.status_code}: {response.text[:200]}")
    try:
        answer = response.json()
    except ValueError as exc:
        raise ExpoError("not JSON") from exc
    if not isinstance(answer, dict) or "data" not in answer:
        raise ExpoError(f"unexpected answer: {str(answer)[:200]}")
    return answer["data"]


def expo_message(push_token: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    data = {k: payload[k] for k in ("link", "tag", "event", "organisation") if payload.get(k)}
    return {
        "to": push_token,
        "title": payload.get("title", ""),
        "body": payload.get("body", ""),
        "data": data,
        "sound": "default",
        "priority": "high",
        "channelId": "default",
    }


def send_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """POST to Expo's send endpoint; one ticket per message, in order."""
    tickets = _post(str(settings.NUMO9_EXPO_PUSH_URL), messages)
    if not isinstance(tickets, list) or len(tickets) != len(messages):
        raise ExpoError("ticket count does not match")
    return [t if isinstance(t, dict) else {} for t in tickets]


def get_receipts(ticket_ids: list[str]) -> dict[str, dict[str, Any]]:
    receipts = _post(str(settings.NUMO9_EXPO_RECEIPTS_URL), {"ids": ticket_ids})
    return receipts if isinstance(receipts, dict) else {}


def _error_of(answer: Mapping[str, Any]) -> str:
    details = answer.get("details") or {}
    error = details.get("error") if isinstance(details, dict) else None
    return str(error or answer.get("message") or "error")[:64]


def revoke_push_token(device: Any) -> None:
    from numo9.mobile.models import MobileDevice

    MobileDevice.objects.filter(pk=device.pk, push_token=device.push_token).update(
        push_token_revoked_at=timezone.now(), updated_at=timezone.now()
    )
    logger.info("push.token_revoked", extra={"device": str(device.public_id)})


@shared_task(bind=True, name=SEND_TASK, queue=HIGH, acks_late=True, max_retries=5)  # type: ignore[untyped-decorator]
def send_push(self: Any, message_ids: list[int]) -> dict[str, int]:
    """Send queued push messages through Expo (module docstring)."""
    from numo9.mobile.models import FAILED, QUEUED, SENT, PushMessage

    counts = {"sent": 0, "failed": 0}
    rows = list(
        PushMessage.objects.select_related("device")
        .filter(pk__in=message_ids, status=QUEUED)
        .order_by("pk")
    )
    for start in range(0, len(rows), SEND_BATCH):
        batch = [
            row
            for row in rows[start : start + SEND_BATCH]
            if row.device.push_token and row.device.revoked_at is None
        ]
        if not batch:
            continue
        try:
            tickets = send_messages([expo_message(r.device.push_token, r.payload) for r in batch])
        except ExpoError as exc:  # still queued: tried again with backoff (Expo down, 5xx…)
            logger.warning("push.send_failed", extra={"error": str(exc)[:200]})
            raise self.retry(exc=exc, countdown=60 * 2**self.request.retries) from exc
        now = timezone.now()
        for row, ticket in zip(batch, tickets, strict=True):
            row.sent_at, row.payload = now, {}
            if ticket.get("status") == "ok" and ticket.get("id"):
                row.status, row.ticket_id = SENT, str(ticket["id"])[:64]
                counts["sent"] += 1
            else:
                row.status, row.error = FAILED, _error_of(ticket)
                counts["failed"] += 1
                if row.error == NOT_REGISTERED:
                    revoke_push_token(row.device)
            row.save(update_fields=["status", "ticket_id", "error", "sent_at", "payload"])
    return counts


@platform_job(name=RECEIPTS_JOB, queue=IO, label=gettext_lazy("Check push notification receipts"))
def check_push_receipts() -> dict[str, int]:
    """Beat, every 15 minutes: Expo's receipts of the pushes sent 15+ minutes ago."""
    from numo9.mobile.models import DELIVERED, SENT, UNDELIVERED, PushMessage

    now = timezone.now()
    counts = {"delivered": 0, "undelivered": 0, "revoked": 0, "expired": 0}
    due = list(
        PushMessage.objects.select_related("device")
        .filter(status=SENT, sent_at__lte=now - RECEIPT_AFTER)
        .exclude(ticket_id="")
        .order_by("sent_at")[:10_000]
    )
    for start in range(0, len(due), RECEIPT_BATCH):
        batch = due[start : start + RECEIPT_BATCH]
        receipts = get_receipts([row.ticket_id for row in batch])
        for row in batch:
            receipt = receipts.get(row.ticket_id)
            if receipt is None:
                if row.sent_at is not None and now - row.sent_at > RECEIPT_GIVE_UP:
                    row.status, row.checked_at = UNDELIVERED, now
                    row.error = "no receipt"
                    row.save(update_fields=["status", "checked_at", "error"])
                    counts["expired"] += 1
                continue
            row.checked_at = now
            if receipt.get("status") == "ok":
                row.status = DELIVERED
                counts["delivered"] += 1
            else:
                row.status, row.error = UNDELIVERED, _error_of(receipt)
                counts["undelivered"] += 1
                if row.error == NOT_REGISTERED:
                    revoke_push_token(row.device)
                    counts["revoked"] += 1
            row.save(update_fields=["status", "checked_at", "error"])
    return counts


# ---- the console's test push (U-06) -------------------------------------------------------------


def send_test_push(device: Any) -> int:
    """Queue a fixed, amount-free message to ``device``; returns the message id."""
    lang = normalise_locale(getattr(device.user, "locale", None)) or DEFAULT
    with translation.override(lang):
        payload = {
            "title": _("Test notification from Numo9"),
            "body": _("Push notifications work on this device."),
            "lang": lang,
            "link": "/",
            "event": "test",
        }
    return queue([device], "test", payload)[0]
