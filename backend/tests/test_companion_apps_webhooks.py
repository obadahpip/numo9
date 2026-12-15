"""W-02-T10 — webhook binding: the manifest's subscriptions are created on install; deliveries
check the installation's status at send time.

Acceptance: webhooks are delivered while installed, paused while suspended (sent on resume), and
zero after uninstall — an in-flight delivery included."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import transaction

from numo9.companion_apps.models import InstallationWebhook, InstallStatus
from numo9.companion_apps.webhooks import unsubscribe
from numo9.public_api import delivery
from numo9.public_api.delivery import Outcome, deliver_due, fan_out
from numo9.public_api.events import publish
from numo9.public_api.models import DeliveryStatus, WebhookDelivery
from numo9.tenancy.context import org_context
from tests.companion_app_helpers import install_app, registered
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db
HOOKS = [{"url": "https://hooks.numo9.ca/bank", "events": ["invoice.posted", "stock.moved"]}]


class Sink:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def __call__(self, url: str, body: bytes, headers: dict[str, str], timeout: float) -> Outcome:
        self.urls.append(url)
        return Outcome(200, "{}")


@pytest.fixture
def sink(monkeypatch: pytest.MonkeyPatch) -> Sink:
    found = Sink()
    monkeypatch.setattr(delivery, "TRANSPORT", [found])
    return found


def emit(org: Any, n: int) -> None:
    with org_context(org), transaction.atomic():
        publish(
            org,
            "invoice.posted",
            key=f"invoice.posted:t10-{n}",
            aggregate=("sales.invoice", f"inv-{n}"),
            payload={"invoice": f"inv-{n}"},
        )


def test_subscriptions_follow_the_installation(sink: Sink) -> None:
    registered(webhooks=HOOKS)
    org, owner = org_and_owner()
    installation = install_app(org, owner)
    with org_context(org):
        (binding,) = InstallationWebhook.objects.select_related("endpoint")
    assert binding.endpoint.url == HOOKS[0]["url"]
    assert binding.endpoint.events == ["invoice.posted", "stock.moved"]

    emit(org, 1)  # installed → delivered
    fan_out()
    assert deliver_due(org) == 1 and sink.urls == [HOOKS[0]["url"]]

    with org_context(org):  # suspended → paused, kept pending
        installation.status = InstallStatus.SUSPENDED
        installation.save()
    emit(org, 2)
    fan_out()
    assert deliver_due(org) == 0 and len(sink.urls) == 1
    with org_context(org):
        assert WebhookDelivery.objects.filter(status=DeliveryStatus.PENDING).count() == 1
        installation.status = InstallStatus.INSTALLED  # resumed → sent
        installation.save()
    assert deliver_due(org) == 1 and len(sink.urls) == 2


def test_in_flight_delivery_is_dropped_after_uninstall(sink: Sink) -> None:
    registered(webhooks=HOOKS)
    org, owner = org_and_owner()
    installation = install_app(org, owner)
    emit(org, 3)
    fan_out()  # the delivery is scheduled …
    with org_context(org):
        installation.status = InstallStatus.UNINSTALLED  # … and the app uninstalled before send
        installation.save()
    assert deliver_due(org) == 0 and sink.urls == []
    with org_context(org):
        assert WebhookDelivery.objects.get().status == DeliveryStatus.ABANDONED
        unsubscribe(installation)
    emit(org, 4)
    assert fan_out() == 0  # the endpoint is gone: nothing more is fanned out
    assert deliver_due(org) == 0 and sink.urls == []


def test_apps_without_webhooks_create_none() -> None:
    registered()
    org, owner = org_and_owner()
    install_app(org, owner)
    with org_context(org):
        assert not InstallationWebhook.objects.exists()
