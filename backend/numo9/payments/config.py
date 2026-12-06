"""Stripe configuration of online payments (P-01-T04; environment separation in P-01-T05).

``secret_key()`` — the platform key Connect calls are made with (``STRIPE_SECRET_KEY``);
``current_mode()`` — ``live`` for a live key (``sk_live_`` / ``rk_live_``), else ``test``.
"""

from __future__ import annotations

from django.conf import settings

from .models import GatewayMode

LIVE_PREFIXES = ("sk_live_", "rk_live_")


def secret_key() -> str:
    return str(getattr(settings, "STRIPE_SECRET_KEY", "") or "")


def current_mode() -> str:
    return GatewayMode.LIVE if secret_key().startswith(LIVE_PREFIXES) else GatewayMode.TEST
