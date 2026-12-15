"""Request log of the public API (W-01-T27).

``record(principal, request, response, started)`` writes one ``ApiRequestLog`` row per call
with a credential (``PublicAPIView.finalize_response``): kind, id and name of the credential,
method, **path only** (no query string: filters such as ``?email=`` could carry personal data),
status, latency, request id; then the ``AFTER_RECORD`` hooks (W-02-T22: the health of a
companion-app installation). A logging failure never fails the call. Rows older than
``RETENTION`` (30 days) are purged daily (``tasks.purge``).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import org_context

from .models import ApiRequestLog

RETENTION = timedelta(days=30)
logger = logging.getLogger("numo9.public_api")

#: ``hook(principal, status_code)`` after each logged call (W-02-T22: companion-app health).
AFTER_RECORD: list[Callable[[Any, int], None]] = []


def record(principal: Any, request: Any, response: Any, started: float) -> None:
    raw = getattr(request, "_request", request)
    try:
        with org_context(principal.organisation), transaction.atomic():
            ApiRequestLog.objects.create(
                organisation=principal.organisation,
                credential_kind=principal.kind,
                credential_id=str(principal.id),
                credential_name=str(principal.name)[:100],
                method=(request.method or "")[:8],
                path=str(raw.path)[:500],
                status_code=int(response.status_code),
                latency_ms=max(0, int((time.monotonic() - started) * 1000)),
                request_id=str(getattr(raw, "request_id", "") or "")[:64],
            )
            for hook in AFTER_RECORD:
                hook(principal, int(response.status_code))
    except Exception:  # noqa: BLE001 — the call's answer matters more than its log line
        logger.exception("public_api.request_log_failed")


def purge_expired(organisation: Any, now: Any = None) -> int:
    cutoff = (now or timezone.now()) - RETENTION
    with org_context(organisation):
        deleted, _ = ApiRequestLog.objects.filter(created_at__lt=cutoff).delete()
    return int(deleted)
