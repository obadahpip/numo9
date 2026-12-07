"""``Idempotency-Key`` for POST (W-01-T10, ADR-0019 § Requests and responses).

A client that retries a POST (timeout, dropped connection) sends the same ``Idempotency-Key``
(1–255 printable ASCII characters). Per credential and key, for 24 hours:

- first time: an ``IdempotencyRecord`` is written (committed at once, so a concurrent retry sees
  it), the operation runs, its status, body and ``Location`` / ``ETag`` headers are stored;
- same key, same request (method, path, JSON body — the fingerprint) → the stored response,
  with ``Idempotent-Replayed: true``; the operation does **not** run again;
- same key, different request → **422** ``idempotency_key_reused``;
- same key while the first is still running → **409** ``idempotency_in_progress``;
- a 5xx outcome is not stored (the record is dropped): retrying runs the operation again.

The check happens after authentication, rate limiting and permission checks: a refused call is
never stored. ``purge_expired`` (daily, by beat) removes records older than 24 hours.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import timedelta
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.response import Response

from numo9.i18n.errors import define

from .auth import Principal
from .models import IdempotencyRecord

HEADER = "Idempotency-Key"
TTL = timedelta(hours=24)
KEY_RE = re.compile(r"^[\x21-\x7e]{1,255}$")
KEPT_HEADERS = ("Location", "ETag")

KEY_INVALID = define(
    "public_api.idempotency_key_invalid",
    _("The Idempotency-Key header must be 1 to 255 printable characters without spaces."),
)
KEY_REUSED = define(
    "public_api.idempotency_key_reused",
    _(
        "This Idempotency-Key was already used for a different request in the last 24 hours. "
        "Use a new key for a new request."
    ),
    status.HTTP_422_UNPROCESSABLE_ENTITY,
)
IN_PROGRESS = define(
    "public_api.idempotency_in_progress",
    _("A request with this Idempotency-Key is still being processed. Retry in a few seconds."),
    status.HTTP_409_CONFLICT,
)


class Replay(Exception):  # noqa: N818 — a control-flow signal, not an error
    """Raised in ``initial()`` to answer with the stored response instead of running again."""

    def __init__(self, response: Response) -> None:
        self.response = response


def _default(value: Any) -> Any:
    name = getattr(value, "name", None)
    size = getattr(value, "size", None)
    if name is not None and size is not None:  # an uploaded file
        return {"file": name, "size": size}
    return str(value)


def fingerprint(method: str, path: str, data: Any) -> str:
    body = json.dumps(data, sort_keys=True, default=_default, separators=(",", ":"))
    return hashlib.sha256(f"{method.upper()} {path}\n{body}".encode()).hexdigest()


def begin(principal: Principal, key: str, method: str, path: str, data: Any) -> IdempotencyRecord:
    """Claim the key, or raise ``Replay`` / the 409 / 422 errors (module docstring)."""
    from .errors import catalogue_error

    if not KEY_RE.match(key):
        raise catalogue_error(KEY_INVALID)
    digest = fingerprint(method, path, data)
    now = timezone.now()
    found = IdempotencyRecord.objects.filter(credential_id=principal.id, key=key).first()
    if found is not None and found.expires_at <= now:
        found.delete()
        found = None
    if found is None:
        record = IdempotencyRecord(
            organisation=principal.organisation,
            credential_id=principal.id,
            key=key,
            method=method.upper(),
            path=path[:500],
            request_hash=digest,
            expires_at=now + TTL,
        )
        try:
            with transaction.atomic():
                record.save()
        except IntegrityError:  # a concurrent retry claimed it a moment ago
            raise catalogue_error(IN_PROGRESS) from None
        return record
    if found.request_hash != digest:
        raise catalogue_error(KEY_REUSED)
    if found.completed_at is None:
        raise catalogue_error(IN_PROGRESS)
    headers = dict(found.response_headers)
    response = Response(
        found.response_body,
        status=found.status_code,
        content_type=headers.pop("Content-Type", None),
    )
    for name, value in headers.items():
        response[name] = value
    response["Idempotent-Replayed"] = "true"
    raise Replay(response)


def finish(record: IdempotencyRecord, response: Any) -> None:
    """Store the outcome; a 5xx (or no JSON body) drops the claim so a retry runs again."""
    data = getattr(response, "data", None)
    if response.status_code >= 500:
        IdempotencyRecord.objects.filter(pk=record.pk).delete()
        return
    headers = {name: response[name] for name in KEPT_HEADERS if response.has_header(name)}
    if getattr(response, "content_type", None):
        headers["Content-Type"] = response.content_type
    IdempotencyRecord.objects.filter(pk=record.pk).update(
        status_code=response.status_code,
        response_body=json.loads(json.dumps(data, default=str)) if data is not None else None,
        response_headers=headers,
        completed_at=timezone.now(),
    )


def purge_expired(organisation: Any) -> int:
    from numo9.tenancy.context import org_context

    with org_context(organisation):
        deleted, _ = IdempotencyRecord.objects.filter(expires_at__lte=timezone.now()).delete()
    return int(deleted)
