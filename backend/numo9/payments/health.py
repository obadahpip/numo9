"""The online-payments status card's data (P-01-T12, gap 5).

``health_card(organisation)`` is built **only from local tables** — it never calls Stripe, so the
card renders when Stripe is slow or down (Xero's card failed with "Unable to load – Refresh"):

- ``state`` — ``not_connected`` · ``onboarding`` · ``active`` · ``restricted`` (restricted or
  rejected by Stripe) · ``unreachable`` (the background check couldn't reach Stripe; wins over the
  others while it lasts);
- figures: **volume** of the last 30 days (payments into Stripe Clearing: count and amount),
  **pending** (what Stripe Clearing still holds — waiting for a payout), **failed** payments of
  the last 30 days (``FAILED_COUNTERS``, filled by P-02), the **last webhook** received, the last
  status refresh and the last check;
- for ``unreachable``: since when, the reason, the incident reference and a sentence ("Stripe
  unreachable since 09:58, retrying") — the figures stay (they're local);
- the banner of a restricted / incomplete account (``presentation.banner_for``).

``ping_gateways()`` (Celery beat every 5 minutes, ``numo9.payments.ping_gateways``) asks Stripe
about each active account: a successful answer refreshes its status (``onboarding.refresh``, so a
restriction found this way is notified like a webhook) and clears the unreachable mark; Stripe not
answering sets ``unreachable_since`` (kept from the first failure), the reason and an incident
reference (``INC-XXXX``, kept for the whole outage); a refusal (Stripe answered with an error) is
logged, not shown as an outage.
"""

from __future__ import annotations

import datetime as dt
import logging
import secrets
import string
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.db.models import Count, Max, Sum
from django.utils import timezone
from django.utils.formats import time_format
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import ConnectEvent, GatewayStatus, PaymentGatewayAccount
from .onboarding import active_gateway
from .presentation import banner_for

logger = logging.getLogger("numo9.payments")

WINDOW_DAYS = 30
#: ``(gateway, since) → int``: failed payments since a time (P-02 counts its online payments).
FAILED_COUNTERS: list[Callable[[PaymentGatewayAccount, dt.datetime], int]] = []
STATE_OF: dict[str, str] = {
    GatewayStatus.ONBOARDING: "onboarding",
    GatewayStatus.ACTIVE: "active",
    GatewayStatus.RESTRICTED: "restricted",
    GatewayStatus.REJECTED: "restricted",
}


def _iso(value: dt.datetime | None) -> str | None:
    return value.isoformat() if value else None


def _money(value: Any) -> str:
    return f"{Decimal(value or 0):.2f}"


def _figures(gateway: PaymentGatewayAccount, now: dt.datetime) -> dict[str, Any]:
    from numo9.banking.balances import ledger_balance
    from numo9.ledger.models import JournalLine, JournalStatus

    since = now - dt.timedelta(days=WINDOW_DAYS)
    last_event = ConnectEvent.objects.filter(gateway=gateway).aggregate(at=Max("received_at"))["at"]
    failed = sum(counter(gateway, since) for counter in FAILED_COUNTERS)
    volume = {"count": 0, "amount": "0.00"}
    pending = "0.00"
    clearing = gateway.clearing_account
    if gateway.organisation is not None and clearing is not None:
        with org_context(gateway.organisation):
            rows = JournalLine.objects.filter(
                account_id=clearing.gl_account_id,
                entry__status__in=(JournalStatus.POSTED, JournalStatus.REVERSED),
                entry__reversal_of__isnull=True,
                debit__gt=0,
                date__gte=since.date(),
            ).aggregate(count=Count("id"), amount=Sum("debit"))
            volume = {"count": int(rows["count"] or 0), "amount": _money(rows["amount"])}
            pending = _money(ledger_balance(clearing))
    return {
        "currency": gateway.default_currency,
        "volume_30_days": volume,
        "pending_payout": pending,
        "failed_30_days": failed,
        "last_webhook_at": _iso(last_event),
        "status_refreshed_at": _iso(gateway.status_synced_at),
        "last_checked_at": _iso(gateway.last_ping_at),
        "as_of": now.isoformat(),
    }


def card_for(gateway: PaymentGatewayAccount | None) -> dict[str, Any]:
    now = timezone.now()
    if gateway is None:
        return {"state": "not_connected", "figures": None, "banner": None, "unreachable": None}
    state = STATE_OF.get(gateway.status, "onboarding")
    unreachable = None
    if gateway.unreachable_since is not None:
        state = "unreachable"
        since = timezone.localtime(gateway.unreachable_since)
        unreachable = {
            "since": gateway.unreachable_since.isoformat(),
            "reason": gateway.unreachable_reason,
            "incident_id": gateway.incident_id,
            "message": _("Stripe unreachable since %(time)s, retrying.")
            % {"time": time_format(since, "H:i")},
        }
    return {
        "state": state,
        "status": gateway.status,
        "account": gateway.masked_account,
        "mode": gateway.mode,
        "charges_enabled": gateway.charges_enabled,
        "payouts_enabled": gateway.payouts_enabled,
        "figures": _figures(gateway, now),
        "banner": banner_for(gateway),
        "unreachable": unreachable,
    }


def health_card(organisation: Any) -> dict[str, Any]:
    return card_for(active_gateway(organisation=organisation))


def _incident() -> str:
    return "INC-" + "".join(
        secrets.choice(string.ascii_uppercase + string.digits) for _ in range(4)
    )


def ping(gateway: PaymentGatewayAccount) -> str:
    """Ask Stripe about one account; ``ok``, ``unreachable`` or ``refused``."""
    from .errors import GatewayError
    from .onboarding import refresh

    now = timezone.now()
    try:
        refreshed = refresh(gateway)
    except GatewayError as error:
        fields: dict[str, Any] = {"last_ping_at": now}
        if error.reachable:
            logger.warning("payments.ping.refused", extra={"gateway": str(gateway.public_id)})
            PaymentGatewayAccount.objects.filter(pk=gateway.pk).update(**fields)
            return "refused"
        current = PaymentGatewayAccount.objects.get(pk=gateway.pk)
        fields["unreachable_reason"] = (error.reason or "no answer")[:255]
        if current.unreachable_since is None:
            fields["unreachable_since"] = now
            fields["incident_id"] = _incident()
        PaymentGatewayAccount.objects.filter(pk=gateway.pk).update(**fields)
        logger.warning("payments.ping.unreachable", extra={"gateway": str(gateway.public_id)})
        return "unreachable"
    PaymentGatewayAccount.objects.filter(pk=refreshed.pk).update(
        last_ping_at=now, unreachable_since=None, unreachable_reason="", incident_id=""
    )
    return "ok"


def ping_gateways() -> dict[str, int]:
    counts = {"ok": 0, "unreachable": 0, "refused": 0}
    rows = PaymentGatewayAccount.objects.filter(disconnected_at__isnull=True).exclude(
        stripe_account_id=""
    )
    for gateway in rows.order_by("id"):
        counts[ping(gateway)] += 1
    return counts
