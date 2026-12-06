"""Stripe configuration and secrets of online payments (P-01-T04, P-01-T05, ADR-0020).

**Environment separation.** Each environment has its own secrets file (``infra/secrets``): test
keys on staging and development, live keys on production. ``secret_key()`` returns the platform
key Connect calls are made with (``STRIPE_SECRET_KEY``) — except a **live** key (``sk_live_`` /
``rk_live_``) where ``NUMO9_STRIPE_LIVE_ALLOWED`` is not set (only ``settings.prod`` sets it):
then it returns "" (no gateway: 503 ``payments.unavailable``), logs
``payments.live_key_refused`` (never the key) and the system check ``payments.E001`` fails at
start-up. ``current_mode()`` is ``live`` for a live key, else ``test``; a gateway account keeps the
mode it was created in and is never used with the other mode's key (``assert_mode``, 409
``payments.mode_mismatch``).

**Per-organisation keys** (Standard accounts, the ADR's alternative) are stored only in the
encrypted ``PaymentGatewayAccount.secret_key`` field (S-03 envelope encryption; the database holds
``n9e1:…``), never logged (the logging scrubber redacts ``sk_/rk_/whsec_`` shapes), never
answered by the API. ``store_account_key(account, key)`` validates the shape and the mode;
``manage.py rotate_payment_keys`` replaces one (read from standard input, verified with Stripe)
and ``manage.py rotate_field_encryption`` re-wraps every stored value under a new data key.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from django.conf import settings
from django.core import checks
from django.utils.translation import gettext_lazy as _

from numo9.i18n.errors import CatalogueError, define

from .models import GatewayMode

logger = logging.getLogger("numo9.payments")

LIVE_PREFIXES = ("sk_live_", "rk_live_")
KEY_SHAPE = re.compile(r"^(?:sk|rk)_(test|live)_[A-Za-z0-9]{8,}$")

MODE_MISMATCH = define(
    "payments.mode_mismatch",
    _("This Stripe account was connected in another mode (test / live) than this server uses."),
    409,
)
KEY_INVALID = define(
    "payments.key_invalid",
    _("That isn't a Stripe secret or restricted key of the mode this server uses."),
)


def live_allowed() -> bool:
    return bool(getattr(settings, "NUMO9_STRIPE_LIVE_ALLOWED", False))


def _configured_key() -> str:
    return str(getattr(settings, "STRIPE_SECRET_KEY", "") or "")


def secret_key() -> str:
    """The platform key for Connect calls, or "" when none may be used (module docstring)."""
    key = _configured_key()
    if key.startswith(LIVE_PREFIXES) and not live_allowed():
        logger.warning("payments.live_key_refused", extra={"reason": "live key outside production"})
        return ""
    return key


def current_mode() -> str:
    return GatewayMode.LIVE if secret_key().startswith(LIVE_PREFIXES) else GatewayMode.TEST


def key_mode(key: str) -> str | None:
    found = KEY_SHAPE.match(key or "")
    return found.group(1) if found else None


def assert_mode(account: Any) -> None:
    """Refuse to use an account created in the other mode (409 ``payments.mode_mismatch``)."""
    if account.mode != current_mode():
        raise CatalogueError(MODE_MISMATCH)


def store_account_key(account: Any, key: str) -> None:
    """Keep a Standard account's own key in the encrypted field (validated, never logged)."""
    mode = key_mode(key)
    if mode is None or mode != account.mode or (mode == "live" and not live_allowed()):
        raise CatalogueError(KEY_INVALID)
    account.secret_key = key
    account.save(update_fields=["secret_key", "updated_at"])
    logger.info("payments.account_key_stored", extra={"gateway": str(account.public_id)})


def application_fee(amount_cents: int) -> int:
    """The platform's application fee on a charge (ADR-0020: 0 unless the setting is above 0)."""
    bps = int(getattr(settings, "NUMO9_CONNECT_APPLICATION_FEE_BPS", 0) or 0)
    if bps <= 0 or amount_cents <= 0:
        return 0
    return (amount_cents * bps + 5_000) // 10_000


@checks.register(checks.Tags.security)
def check_stripe_keys(app_configs: Any = None, **kwargs: Any) -> list[checks.CheckMessage]:
    """``payments.E001``: a live Stripe key outside production; ``payments.E002``: a Connect
    webhook secret that isn't a signing secret."""
    problems: list[checks.CheckMessage] = []
    if _configured_key().startswith(LIVE_PREFIXES) and not live_allowed():
        problems.append(
            checks.Error(
                "A live Stripe key is configured outside production.",
                hint="Use test keys (sk_test_…) on staging and development (P-01-T05).",
                id="payments.E001",
            )
        )
    hook = str(getattr(settings, "STRIPE_CONNECT_WEBHOOK_SECRET", "") or "")
    if hook and not hook.startswith("whsec_"):
        problems.append(
            checks.Error(
                "STRIPE_CONNECT_WEBHOOK_SECRET is not a Stripe signing secret (whsec_…).",
                id="payments.E002",
            )
        )
    return problems
