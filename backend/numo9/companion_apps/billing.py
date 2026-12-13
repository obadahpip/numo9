"""Add-on billing of companion apps (W-02-T11, ADR-0022 § Entitlement): the outbox consumer.

Install and uninstall write ``companion_app.addon.started`` / ``companion_app.addon.ended`` to the
transactional outbox in their own transaction; ``process_addon_events()`` (background job
``numo9.companion_apps.addon_billing``, every 5 minutes) applies them after commit, oldest first:

- a **CAD 0.00** add-on needs nothing at Stripe: the event is marked dispatched;
- a **paid** add-on is a Stripe subscription item with proration (``create_prorations``) on the
  organisation's subscription — applied through ``BILLING_HANDLERS`` (a seam for the gateway);
  without a handler (no paid app is offered yet: the pricing decision is the client's, Phase 8
  §1.5) the event stays pending and is retried, so nothing is lost.

The entitlement itself never waits for Stripe: the add-on product is entitled from the moment the
installation commits and ends with the uninstall (``products.installed_addons``).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.utils import timezone

logger = logging.getLogger("numo9.companion_apps")

EVENT_TYPES = ("companion_app.addon.started", "companion_app.addon.ended")

#: ``handler(event) -> bool`` applies a paid add-on change at Stripe (True when applied).
BILLING_HANDLERS: list[Callable[[Any], bool]] = []


def process_addon_events(limit: int = 200) -> dict[str, int]:
    from numo9.jobs.models import OutboxEvent

    done = waiting = 0
    rows = OutboxEvent._base_manager.filter(
        dispatched_at__isnull=True, event_type__in=EVENT_TYPES
    ).order_by("occurred_at", "pk")[:limit]
    for event in rows:
        price = Decimal(str(event.payload.get("price_monthly") or "0"))
        applied = price == 0 or any(handler(event) for handler in BILLING_HANDLERS)
        if applied:
            OutboxEvent._base_manager.filter(pk=event.pk).update(
                dispatched_at=timezone.now(), attempts=event.attempts + 1
            )
            done += 1
        else:
            OutboxEvent._base_manager.filter(pk=event.pk).update(attempts=event.attempts + 1)
            logger.warning("Paid add-on %s of %s waits for billing.", event.key, event.payload)
            waiting += 1
    return {"applied": done, "waiting": waiting}
