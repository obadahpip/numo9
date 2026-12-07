"""Webhook endpoint health (W-01-T24, [EXTRA E10]).

- **Auto-disable.** After every recorded attempt (``delivery.AFTER_ATTEMPT``): an endpoint whose
  deliveries have been failing continuously for **3 days** (``failing_since`` — reset by any
  success) is disabled: status ``disabled``, ``disabled_at``, the reason; its scheduled deliveries
  are abandoned (a disabled endpoint receives nothing — fan-out skips it too), and the
  organisation's owners and admins are notified (A-07 event ``public_api.webhook_disabled``,
  security category's sibling *system*: in-app and email).
- **Re-enable** (``enable``): back to active with clean counters, and every catalogue event of
  the last **72 hours** it subscribes to that it never received successfully is scheduled again
  (attempt 1, due now, the **same event id** — consumers deduplicate).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text
from numo9.tenancy.context import org_context

from .models import DeliveryStatus, EndpointStatus, WebhookDelivery, WebhookEndpoint

DISABLE_AFTER = timedelta(days=3)
RESEND_WINDOW = timedelta(hours=72)
DISABLED_EVENT = "public_api.webhook_disabled"
RECIPIENT_ROLES: tuple[str, ...] = ("owner", "admin")

register_event(
    DISABLED_EVENT, NotificationCategory.SYSTEM, title_key="notifications.public_api.disabled"
)
register_text(
    "notifications.public_api.disabled",
    _("Webhook endpoint disabled: %(url)s"),
    _(
        "Deliveries to %(url)s have failed for 3 days (last response: %(last)s), so Numo9 stopped "
        "sending events to it. Fix the endpoint, then re-enable it in Settings › Developers › "
        "Webhooks: events of the last 72 hours are sent again."
    ),
)


def recipients(organisation: Any) -> list[Any]:
    from numo9.tenancy.models import OrganisationMember

    return [
        m.user
        for m in OrganisationMember.objects.filter(
            organisation=organisation, role__in=RECIPIENT_ROLES
        )
        .select_related("user")
        .order_by("id")
    ]


def link(endpoint: WebhookEndpoint) -> str:
    org = endpoint.organisation.public_id
    return f"/o/{org}/settings/developers?tab=webhooks&endpoint={endpoint.public_id}"


def _last_response(endpoint: WebhookEndpoint) -> str:
    last = (
        WebhookDelivery.objects.filter(endpoint=endpoint, attempted_at__isnull=False)
        .order_by("-attempted_at", "-pk")
        .first()
    )
    if last is None:
        return "—"
    return str(last.status_code) if last.status_code else (last.error or "—")[:80]


def disable(endpoint: WebhookEndpoint, reason: str, now: Any = None, notify: bool = True) -> None:
    from numo9.notifications.services import notify as send

    now = now or timezone.now()
    with org_context(endpoint.organisation), transaction.atomic():
        endpoint.status = EndpointStatus.DISABLED
        endpoint.disabled_at = now
        endpoint.disabled_reason = reason[:200]
        endpoint.save(update_fields=["status", "disabled_at", "disabled_reason", "updated_at"])
        WebhookDelivery.objects.filter(endpoint=endpoint, status=DeliveryStatus.PENDING).update(
            status=DeliveryStatus.ABANDONED, error="Endpoint disabled."
        )
        people = recipients(endpoint.organisation)
        if notify and people:
            send(
                DISABLED_EVENT,
                people,
                organisation=endpoint.organisation,
                params={"url": endpoint.url, "last": _last_response(endpoint)},
                link=link(endpoint),
            )


def after_attempt(endpoint: WebhookEndpoint, now: Any) -> None:
    if (
        endpoint.status == EndpointStatus.ACTIVE
        and endpoint.failing_since is not None
        and now - endpoint.failing_since >= DISABLE_AFTER
    ):
        disable(endpoint, "Deliveries failed for 3 days.", now)


def enable(endpoint: WebhookEndpoint, now: Any = None) -> int:
    """Re-enable and resend the last 72 h (module docstring); returns deliveries scheduled."""
    from numo9.jobs.models import OutboxEvent

    now = now or timezone.now()
    with org_context(endpoint.organisation), transaction.atomic():
        endpoint.status = EndpointStatus.ACTIVE
        endpoint.disabled_at = None
        endpoint.disabled_reason = ""
        endpoint.failure_count = 0
        endpoint.failing_since = None
        endpoint.save(
            update_fields=[
                "status",
                "disabled_at",
                "disabled_reason",
                "failure_count",
                "failing_since",
                "updated_at",
            ]
        )
        delivered = set(
            WebhookDelivery.objects.filter(
                endpoint=endpoint, status=DeliveryStatus.SUCCEEDED
            ).values_list("event_id", flat=True)
        )
        recent = OutboxEvent.objects.filter(
            event_type__in=list(endpoint.events),
            occurred_at__gte=max(now - RESEND_WINDOW, endpoint.created_at),
        )
        rows = [
            WebhookDelivery(
                organisation=endpoint.organisation,
                endpoint=endpoint,
                outbox_event=event,
                event_id=event.public_id,
                event_type=event.event_type,
                scheduled_at=now,
            )
            for event in recent.order_by("occurred_at", "pk")
            if event.public_id not in delivered
        ]
        WebhookDelivery.objects.bulk_create(rows)
        return len(rows)


def install() -> None:
    from .delivery import AFTER_ATTEMPT

    if after_attempt not in AFTER_ATTEMPT:
        AFTER_ATTEMPT.append(after_attempt)
