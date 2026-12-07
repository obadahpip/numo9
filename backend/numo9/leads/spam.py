"""Spam protection of the public lead endpoint (Q-02-T03).

Three layers, cheapest first:

1. **Rate limit per client address** — ``NUMO9_LEADS_RATE_PER_MINUTE`` (default 10) submissions
   a minute, counted in a fixed one-minute window in the shared cache (Redis in staging/prod).
   Every POST counts, valid or not. The 11th answers **429** ``leads.rate_limited`` with
   ``Retry-After``. The address comes from ``audit.context.client_ip`` (trusted proxies) and is
   used only as a cache key (hashed), never stored on the lead.
2. **Honeypot** — the forms carry a field ``website`` hidden from people (and from assistive
   technology); a bot that fills it gets the same ``202`` as a person, and nothing is stored,
   notified or answered.
3. **CAPTCHA** — when a verifier is configured (``NUMO9_CAPTCHA_VERIFIER``: Turnstile or hCaptcha,
   ``numo9.security.captcha``) every submission must carry a token the provider accepts; else
   **400** ``leads.captcha_failed``. With no verifier (development) this layer is off.
"""

from __future__ import annotations

import hashlib
import time

from django.conf import settings
from django.core.cache import cache

from numo9.security import bruteforce

WINDOW_SECONDS = 60


def limit_per_minute() -> int:
    return int(getattr(settings, "NUMO9_LEADS_RATE_PER_MINUTE", 10))


def _now() -> float:
    return time.time()


def take(address: str | None) -> int:
    """Count one submission from ``address``; returns seconds to wait (0 = allowed)."""
    now = _now()
    window = int(now // WINDOW_SECONDS)
    digest = hashlib.sha256((address or "unknown").encode("utf-8")).hexdigest()[:24]
    key = f"leads:rate:{digest}:{window}"
    if cache.add(key, 1, WINDOW_SECONDS + 5):
        count = 1
    else:
        try:
            count = cache.incr(key)
        except ValueError:  # expired between add and incr
            cache.set(key, 1, WINDOW_SECONDS + 5)
            count = 1
    if count > limit_per_minute():
        return max(1, WINDOW_SECONDS - int(now) % WINDOW_SECONDS)
    return 0


def is_bot(honeypot: str | None) -> bool:
    """Whether the hidden ``website`` field was filled (people never see it)."""
    return bool((honeypot or "").strip())


def captcha_enabled() -> bool:
    return bruteforce.captcha_verifier() is not None


def captcha_ok(token: str | None, address: str | None) -> bool:
    """A configured verifier accepts the token (always True when none is configured)."""
    return bruteforce.captcha_ok(token, address)
