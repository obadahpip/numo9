"""Webhook binding of companion-app installations (W-02-T10, ADR-0022).

- ``subscribe(installation)`` — inside the install transaction: one W-01 ``WebhookEndpoint`` per
  webhook of the installed version's manifest (its URL and events, a fresh signing secret), each
  bound to the installation (``InstallationWebhook``); the W-01 worker signs and delivers them
  like any endpoint.
- ``verdict(endpoint)`` — the delivery worker's send guard: an endpoint of an installation that
  is **uninstalled** drops its due deliveries (an in-flight delivery is never sent after the
  uninstall: the status is read at send time); one that is **suspended** (or whose app / version
  is switched off) keeps them pending — they go out on resume; otherwise send.
- ``unsubscribe(installation)`` — on uninstall (T11): the endpoints are disabled and soft-deleted
  and their pending deliveries abandoned, so nothing more is fanned out or sent.
"""

from __future__ import annotations

from typing import Any

from django.utils import timezone

from numo9.public_api.models import DeliveryStatus, EndpointStatus, WebhookDelivery

from .models import AppInstallation, InstallationWebhook, InstallStatus


def subscribe(installation: AppInstallation) -> list[Any]:
    from numo9.public_api.webhooks import create_endpoint

    made = []
    for hook in installation.app_version.manifest.get("webhooks", []):
        endpoint = create_endpoint(
            installation.organisation,
            url=hook["url"],
            events=list(hook["events"]),
            description=f"{installation.app.display_name('en')} (Numo9 app)",
            created_by=installation.consent_by,
        )
        InstallationWebhook(
            organisation=installation.organisation, installation=installation, endpoint=endpoint
        ).save()
        made.append(endpoint)
    return made


def unsubscribe(installation: AppInstallation, now: Any = None) -> int:
    now = now or timezone.now()
    count = 0
    for binding in installation.webhooks.select_related("endpoint"):
        endpoint = binding.endpoint
        WebhookDelivery.objects.filter(endpoint=endpoint, status=DeliveryStatus.PENDING).update(
            status=DeliveryStatus.ABANDONED, error="The app was uninstalled."
        )
        endpoint.status = EndpointStatus.DISABLED
        endpoint.disabled_at = now
        endpoint.disabled_reason = "The app was uninstalled."
        endpoint.deleted_at = now
        endpoint.save(
            update_fields=["status", "disabled_at", "disabled_reason", "deleted_at", "updated_at"]
        )
        count += 1
    return count


def verdict(endpoint: Any) -> str:
    binding = (
        InstallationWebhook._base_manager.select_related(
            "installation", "installation__app", "installation__app_version"
        )
        .filter(endpoint_id=endpoint.pk)
        .first()
    )
    if binding is None:
        return "send"
    installation = binding.installation
    if installation.status == InstallStatus.UNINSTALLED:
        return "drop"
    if (
        installation.status == InstallStatus.SUSPENDED
        or installation.app.is_disabled
        or installation.app_version.is_disabled
    ):
        return "pause"
    return "send"


def install() -> None:
    from numo9.public_api.delivery import SEND_GUARDS

    from .services import ON_INSTALLED

    if subscribe not in ON_INSTALLED:
        ON_INSTALLED.append(subscribe)
    if verdict not in SEND_GUARDS:
        SEND_GUARDS.append(verdict)
