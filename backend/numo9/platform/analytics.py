"""Server-side analytics goals (Q-04-T09): events the browser can't see reliably.

The website counts its funnel in the browser, cookie-less (Q-01-T26). One goal happens on the
server: **subscription started** — Stripe confirms it by webhook, after the visitor left for
Checkout. ``send_goal(name, path=…, props=…)`` posts it to the same Plausible-compatible events
endpoint (``NUMO9_ANALYTICS_EVENTS_URL``, e.g. ``https://stats.<domain>/api/event``) after the
transaction commits:

    {"name": "subscription_started", "url": "https://www.<domain>/subscribe",
     "domain": "<NUMO9_ANALYTICS_DOMAIN>",
     "props": {"package": "...", "interval": "...", "locale": "en-CA"}}

No personal data: no organisation, user, email or amount — the package code, interval and the
organisation's language (``locale``, ``en-CA`` / ``fr-CA``: the language dimension, X-03-T15).
A generic ``User-Agent`` and no client address are sent (the analytics service then counts it as
a server event, not as a visitor). Off when the URL is empty; a failure is logged and never
affects the caller (billing webhooks).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import requests
from django.conf import settings
from django.db import transaction

logger = logging.getLogger("numo9.platform.analytics")

USER_AGENT = "Numo9-Server/1.0 (+goals)"
TIMEOUT_SECONDS = 3

#: The goals of the funnel (Q-04-T09) and where each is sent from.
GOALS = {
    "trial_started": "browser — organisation sign-up accepted (SignupFunnel)",
    "accountant_signup": "browser — accountant sign-up accepted (SignupFunnel)",
    "demo_created": "browser — demo organisation opened (DemoLauncher)",
    "subscription_started": "server — subscription became active (billing webhook)",
}


def _endpoint() -> str:
    url = str(getattr(settings, "NUMO9_ANALYTICS_EVENTS_URL", "") or "").strip()
    return url if url.startswith("https://") or settings.DEBUG else ""


def _post(body: dict[str, Any]) -> bool:
    try:
        response = requests.post(
            _endpoint(),
            json=body,
            headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException:
        logger.warning("analytics.goal_failed", extra={"goal": body.get("name")})
        return False
    if response.status_code >= 300:
        logger.warning(
            "analytics.goal_refused",
            extra={"goal": body.get("name"), "status": response.status_code},
        )
        return False
    return True


#: The language dimension (X-03-T15): every event, browser or server, carries ``locale``.
LOCALES = ("en-CA", "fr-CA")


def analytics_locale(value: str | None) -> str:
    """``fr-ca`` / ``fr`` / ``fr-CA`` → ``fr-CA``; anything else → ``en-CA`` (the source)."""
    return "fr-CA" if (value or "").strip().lower().startswith("fr") else "en-CA"


def send_goal(
    name: str,
    *,
    path: str = "/",
    props: Mapping[str, str] | None = None,
    locale: str | None = None,
) -> bool:
    """Queue a goal event for after the commit; returns False when analytics is off. ``locale``
    (the organisation's language) becomes the ``locale`` property, the same dimension the
    browser events carry, so the dashboard splits EN and FR (X-03-T15)."""
    if name not in GOALS or not _endpoint():
        return False
    site = str(getattr(settings, "NUMO9_WEBSITE_URL", "")).rstrip("/")
    body: dict[str, Any] = {
        "name": name,
        "url": f"{site}{path}",
        "domain": str(getattr(settings, "NUMO9_ANALYTICS_DOMAIN", "") or "numo9"),
    }
    body["props"] = {
        **{k: str(v)[:100] for k, v in (props or {}).items()},
        "locale": analytics_locale(locale),
    }
    transaction.on_commit(lambda: _post(body))
    return True
