"""Rate limits of the public API (W-01-T09, ADR-0019): two token buckets per call, on the S-06
limiter (``numo9.scale.ratelimit`` — one atomic Lua script in Redis, in-process buckets in dev
and tests):

- **per credential** (API key or OAuth client): ``NUMO9_PUBLIC_API_KEY_RATE_PER_MINUTE`` /
  ``…_KEY_BURST`` (default 3,600 a minute, burst 200);
- **per organisation** across all its credentials: the package's
  ``limits.public_api_requests_per_minute`` / ``public_api_burst`` (U-02) or
  ``NUMO9_PUBLIC_API_ORG_RATE_PER_MINUTE`` / ``…_ORG_BURST`` (default 6,000 a minute, burst 300).

Both buckets are taken; the tighter one is reported on **every** response:

    RateLimit-Limit: 3600
    RateLimit-Remaining: 187
    RateLimit-Reset: 4           (seconds until the bucket is full again)
    RateLimit-Policy: 3600;w=60;burst=200

An empty bucket answers **429** ``rate_limited`` (problem+json) with ``Retry-After`` and
``retry_after``. If the store can't be reached the call goes through (logged), as for S-06.
Separate from the web app's per-organisation bucket (``OrgRateLimitMiddleware``): integrations
can't starve the organisation's people, nor the other way round.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.core.cache import cache

from numo9.scale.ratelimit import Decision, Policy, buckets

from .auth import Principal

KEY_BUCKET = "numo9:ratelimit:public:cred:{id}"
ORG_BUCKET = "numo9:ratelimit:public:org:{org}"


@dataclass(frozen=True)
class Outcome:
    allowed: bool
    limit: int
    remaining: int
    reset: int
    retry_after: int
    policy: Policy

    def headers(self) -> dict[str, str]:
        out = {
            "RateLimit-Limit": str(self.limit),
            "RateLimit-Remaining": str(max(0, self.remaining)),
            "RateLimit-Reset": str(self.reset),
            "RateLimit-Policy": f"{self.policy.per_minute};w=60;burst={self.policy.burst}",
        }
        if not self.allowed:
            out["Retry-After"] = str(self.retry_after)
        return out


def enabled() -> bool:
    return bool(getattr(settings, "NUMO9_PUBLIC_API_RATE_LIMIT_ENABLED", True))


def key_policy() -> Policy:
    return Policy(
        per_minute=int(getattr(settings, "NUMO9_PUBLIC_API_KEY_RATE_PER_MINUTE", 3600)),
        burst=int(getattr(settings, "NUMO9_PUBLIC_API_KEY_BURST", 200)),
    )


def org_policy(organisation: Any) -> Policy:
    cache_key = f"numo9:ratelimit:public:policy:{organisation.public_id}"
    cached = cache.get(cache_key)
    if cached is not None:
        return Policy(*cached)
    from numo9.entitlements.models import current_subscription

    per_minute = int(getattr(settings, "NUMO9_PUBLIC_API_ORG_RATE_PER_MINUTE", 6000))
    burst = int(getattr(settings, "NUMO9_PUBLIC_API_ORG_BURST", 300))
    subscription = current_subscription(organisation)
    package = subscription.package if subscription is not None else None
    if package is not None:
        per_minute = package.limit("public_api_requests_per_minute") or per_minute
        burst = package.limit("public_api_burst") or burst
    policy = Policy(per_minute, burst)
    cache.set(cache_key, (policy.per_minute, policy.burst), 60)
    return policy


def _reset(decision: Decision, policy: Policy) -> int:
    return math.ceil(max(0, policy.burst - decision.remaining) / policy.rate)


def take(principal: Principal, now: float | None = None) -> Outcome | None:
    """Take one token from both buckets; None when the store couldn't decide."""
    import logging

    moment = time.time() if now is None else now
    checks = (
        (KEY_BUCKET.format(id=principal.id), key_policy()),
        (
            ORG_BUCKET.format(org=principal.organisation.public_id),
            org_policy(principal.organisation),
        ),
    )
    outcomes: list[Outcome] = []
    for bucket, policy in checks:
        try:
            decision = buckets().take(bucket, policy, moment)
        except Exception:  # noqa: BLE001 — the limiter must not take the API down
            logging.getLogger("numo9.public_api").warning("ratelimit.unavailable", exc_info=True)
            return None
        outcomes.append(
            Outcome(
                allowed=decision.allowed,
                limit=policy.per_minute,
                remaining=decision.remaining,
                reset=_reset(decision, policy),
                retry_after=max(1, decision.retry_after),
                policy=policy,
            )
        )
        if not decision.allowed:
            return outcomes[-1]
    return min(outcomes, key=lambda o: o.remaining / max(1, o.policy.burst))
