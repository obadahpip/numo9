"""The provider call log (P-06-T05): every call to an adapter is logged, secrets redacted.

``call(provider, operation, fn, *, organisation, idempotency_key="", ref="", request=None)`` runs
``fn()`` (the adapter call), times it and writes one ``ProviderCall``:

- ``request`` — the request as JSON (dataclasses are converted), **redacted** before it is stored
  (``numo9.security.scrubbing.scrub``: keys naming secrets — password, token, api key,
  authorization, account / transit / institution numbers… — are replaced whole; SIN-, card- and
  bank-account-shaped numbers in text become ``[REDACTED]``); ``request_hash`` is the SHA-256 of
  the canonical unredacted request (stable key order), so the same idempotency key sent with a
  different request can be detected without keeping the values;
- ``response`` — the raw result (or the error and its code) as JSON, stored **encrypted**;
- ``outcome`` — ok, error or timeout (``ProviderTimeout``), the normalised ``status`` when the
  result has one, ``error_code`` and ``http_status`` from a ``ProviderError``'s params.

The error is re-raised after it is logged. The row follows the caller's transaction (call it
outside a transaction — as the G-09 services do — for the row to stay whatever happens next).
``redact(value)`` is exposed for the webhook endpoint and the tests.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import json
import time
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from numo9.security.scrubbing import REDACTED, scrub

from .interface import ProviderError, ProviderTimeout

#: Keys always redacted in provider requests on top of the S-03 sensitive words (bank details
#: and credentials a provider request may carry).
EXTRA_SECRET_KEYS = frozenset(
    {
        "account",
        "account_number",
        "transit",
        "institution",
        "routing",
        "client_secret",
        "api_key",
        "private_key",
        "signature",
        "credentials",
    }
)


def _jsonable(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {k: _jsonable(v) for k, v in dataclasses.asdict(value).items()}
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [_jsonable(v) for v in value]
    if isinstance(value, dt.date | dt.datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    if value is None or isinstance(value, str | int | float | bool):
        return value
    return str(value)


def redact(value: Any) -> Any:
    """A JSON copy of ``value`` with secrets removed (module docstring)."""

    def by_key(item: Any) -> Any:
        if isinstance(item, dict):
            return {
                k: (
                    REDACTED
                    if k.lower() in EXTRA_SECRET_KEYS and v not in (None, "")
                    else by_key(v)
                )
                for k, v in item.items()
            }
        if isinstance(item, list):
            return [by_key(v) for v in item]
        return item

    return scrub(by_key(_jsonable(value)))


def request_hash(value: Any) -> str:
    canonical = json.dumps(_jsonable(value), sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def call[T](
    provider: Any,
    operation: str,
    fn: Callable[[], T],
    *,
    organisation: Any,
    idempotency_key: str = "",
    ref: str = "",
    request: Any = None,
    attempt: int = 1,
) -> T:
    """Run and log one adapter call (module docstring)."""
    started = time.monotonic()
    try:
        result = fn()
    except ProviderError as error:
        _write(
            provider,
            operation,
            organisation,
            idempotency_key,
            ref,
            request,
            {"error": error.code, "message": str(error), "params": error.params},
            outcome="timeout" if isinstance(error, ProviderTimeout) else "error",
            error_code=error.code,
            http_status=error.params.get("http_status"),
            started=started,
            attempt=attempt,
        )
        raise
    _write(
        provider,
        operation,
        organisation,
        idempotency_key,
        ref or str(getattr(result, "ref", "") or ""),
        request,
        _jsonable(result),
        outcome="ok",
        status=str(getattr(result, "status", "") or ""),
        started=started,
        attempt=attempt,
    )
    return result


def _write(
    provider: Any,
    operation: str,
    organisation: Any,
    key: str,
    ref: str,
    request: Any,
    response: Any,
    *,
    outcome: str,
    started: float,
    attempt: int,
    status: str = "",
    error_code: str = "",
    http_status: Any = None,
) -> None:
    from numo9.tenancy.context import org_context

    from .models import ProviderCall

    with org_context(organisation):
        ProviderCall(
            organisation=organisation,
            provider_key=getattr(provider, "key", str(provider))[:40],
            operation=operation,
            idempotency_key=(key or "")[:120],
            provider_ref=(ref or "")[:120],
            request_hash=request_hash(request) if request is not None else "",
            request=redact(request) if request is not None else {},
            response=json.dumps(_jsonable(response), sort_keys=True, default=str),
            outcome=outcome,
            status=status[:16],
            error_code=error_code[:80],
            http_status=http_status if isinstance(http_status, int) else None,
            latency_ms=max(0, int((time.monotonic() - started) * 1000)),
            attempt=attempt,
        ).save()
