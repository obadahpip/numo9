"""Stripe Connect webhook endpoint (P-01-T06): ``POST /webhooks/stripe/connect/``.

1. **Signature** — the ``Stripe-Signature`` header is verified against the raw body with the
   Connect endpoint's signing secret (``STRIPE_CONNECT_WEBHOOK_SECRET``): HMAC-SHA256 of
   ``<timestamp>.<body>``, Stripe's tolerance of 5 minutes stopping old captured requests
   (``gateway.verify_signature``). No secret configured, no header or a wrong / old signature →
   **400**, nothing stored.
2. **Persistence** — the event is stored once by event id (``record_event``).
3. **Dispatch** — a new event is queued for the Celery task
   ``numo9.payments.process_connect_event`` when the transaction commits; the endpoint answers
   **200** at once. A replayed or re-delivered event (same ``evt_`` id) answers 200 ``duplicate``
   and queues nothing.

Not under ``/api/v1/`` and without session or CSRF: Stripe authenticates with the signature.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .events import MalformedEvent, record_event
from .gateway import SignatureInvalid, verify_signature

logger = logging.getLogger("numo9.payments")


def _refuse(reason: str) -> JsonResponse:
    logger.warning("payments.webhook.refused", extra={"reason": reason})
    return JsonResponse({"error": reason}, status=400)


@csrf_exempt
@require_POST
def connect_webhook(request: HttpRequest) -> JsonResponse:
    from .tasks import process_connect_event

    secret = getattr(settings, "STRIPE_CONNECT_WEBHOOK_SECRET", "")
    signature = request.headers.get("Stripe-Signature", "")
    if not secret:
        return _refuse("not_configured")
    if not signature:
        return _refuse("no_signature")
    try:
        event = verify_signature(request.body, signature, secret)
    except SignatureInvalid:
        return _refuse("bad_signature")
    try:
        with transaction.atomic():
            row, created = record_event(event)
            if created:
                transaction.on_commit(lambda: process_connect_event.delay(row.pk))
    except MalformedEvent:
        return _refuse("bad_event")
    logger.info(
        "payments.webhook.received",
        extra={"event": row.event_id, "type": row.type, "duplicate": not created},
    )
    return JsonResponse({"received": True, "duplicate": not created})
