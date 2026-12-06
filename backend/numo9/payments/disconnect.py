"""Disconnecting Stripe (P-01-T16).

``pending_payments(gateway)`` — what still moves through the account, from every registered source
(``PENDING_SOURCES``: ``gateway → (count, amount, label)``): Numo9's own — payouts waiting to be
booked (no payouts bank account yet) — and the invoice payments still processing (PAD, P-02
registers it). ``disconnect(gateway, user)`` refuses (409 ``payments.disconnect.pending``, naming
how many and how much) while anything is pending; otherwise the gateway is marked disconnected
(``disconnected_at``, status ``disconnected``; the slot is free to connect again) and the row is
kept: payouts and refunds Stripe still sends for the account are booked (payout handlers don't need
an active account), account events are ignored. The Stripe account itself stays the
organisation's (an Express account can still log in to its Express dashboard; nothing is deleted
at Stripe).
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.i18n.errors import CatalogueError, define
from numo9.tenancy.context import org_context

from .models import GatewayStatus, PaymentGatewayAccount, StripePayout

PENDING = define(
    "payments.disconnect.pending",
    gettext_lazy(
        "%(count)s payment(s) are still pending (%(amount)s): wait until they settle, then "
        "disconnect."
    ),
    409,
)

Pending = tuple[int, Decimal, str]
#: ``gateway → (count, amount, label)`` of what is still in flight (P-02 adds processing payments).
PENDING_SOURCES: list[Callable[[PaymentGatewayAccount], Pending]] = []


def _waiting_payouts(gateway: PaymentGatewayAccount) -> Pending:
    from django.db.models import Count, Sum

    if gateway.organisation is None:
        return (0, Decimal("0.00"), "")
    with org_context(gateway.organisation):
        rows = StripePayout.objects.filter(gateway=gateway, journal_entry__isnull=True).aggregate(
            count=Count("id"), amount=Sum("amount")
        )
    return (int(rows["count"] or 0), Decimal(rows["amount"] or 0), _("payouts to book"))


PENDING_SOURCES.append(_waiting_payouts)


def pending_payments(gateway: PaymentGatewayAccount) -> dict[str, Any]:
    count, amount, parts = 0, Decimal("0.00"), []
    for source in PENDING_SOURCES:
        n, value, label = source(gateway)
        if n:
            count += n
            amount += value
            parts.append({"label": label, "count": n, "amount": f"{value:.2f}"})
    return {"count": count, "amount": f"{amount:.2f}", "parts": parts}


def disconnect(gateway: PaymentGatewayAccount, user: Any = None) -> PaymentGatewayAccount:
    with transaction.atomic():
        row = PaymentGatewayAccount.objects.select_for_update().get(pk=gateway.pk)
        if row.disconnected_at is not None:
            return row
        pending = pending_payments(row)
        if pending["count"]:
            error = CatalogueError(
                PENDING, count=pending["count"], amount=f"${Decimal(pending['amount']):,.2f}"
            )
            error.extra = {"pending": pending}
            raise error
        row.disconnected_at = timezone.now()
        row.disconnected_by = user if getattr(user, "is_authenticated", False) else None
        row.status = GatewayStatus.DISCONNECTED
        row.save(update_fields=["disconnected_at", "disconnected_by", "status", "updated_at"])
    return row
