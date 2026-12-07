"""Error messages of online payments (P-01…P-05): codes ``payments.*`` in the A-07 catalogue."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _
from rest_framework import status

from numo9.i18n.errors import CatalogueError, define

UNAVAILABLE = define(
    "payments.unavailable",
    _(
        "Online payments aren't set up on this Numo9 server yet. Nothing was changed — contact "
        "Numo9 support."
    ),
    status.HTTP_503_SERVICE_UNAVAILABLE,
)
STRIPE_UNREACHABLE = define(
    "payments.stripe_unreachable",
    _("Stripe isn't responding. Nothing was changed — try again in a few minutes."),
    status.HTTP_503_SERVICE_UNAVAILABLE,
)
STRIPE_REFUSED = define(
    "payments.stripe_refused",
    _("Stripe refused the request: %(reason)s"),
    status.HTTP_502_BAD_GATEWAY,
)
NOT_CONNECTED = define(
    "payments.not_connected",
    _("Online payments aren't connected yet. Connect Stripe in Settings ▸ Payments first."),
    status.HTTP_409_CONFLICT,
)


class PaymentsUnavailable(CatalogueError):
    """No gateway configured (no Stripe key and no test gateway): 503 ``payments.unavailable``."""

    def __init__(self) -> None:
        super().__init__(UNAVAILABLE)


class GatewayError(CatalogueError):
    """Stripe answered with an error (502 ``payments.stripe_refused``, with Stripe's message) or
    did not answer (503 ``payments.stripe_unreachable``). ``reachable`` tells which — the health
    check (P-01-T12) records an unreachable Stripe, not a refusal."""

    def __init__(self, reason: str = "", *, reachable: bool = True) -> None:
        self.reason = reason
        self.reachable = reachable
        if reachable:
            super().__init__(STRIPE_REFUSED, reason=reason or "—")
        else:
            super().__init__(STRIPE_UNREACHABLE)
