"""W-02-T22 (backend) — installation activity and health.

Acceptance: the activity lists the installation's API calls and webhook deliveries; repeated
failures (calls or a failing webhook) turn the health red and notify the owner once; a success
turns it green again."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import transaction
from django.test import Client

from numo9.companion_apps.models import AppInstallation
from numo9.notifications.models import Notification
from numo9.public_api import delivery
from numo9.public_api.delivery import Outcome, deliver_due, fan_out
from numo9.public_api.events import publish
from numo9.tenancy.context import org_context
from tests.companion_app_helpers import app_token, call, install_app, registered
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db
HOOKS = [{"url": "https://hooks.numo9.ca/bank", "events": ["invoice.posted"]}]


def activity(org: Any, owner: Any, installation: Any) -> dict[str, Any]:
    browser = Client()
    browser.force_login(owner)
    url = f"/api/v1/o/{org.public_id}/apps/installations/{installation.public_id}/activity"
    response = browser.get(url)
    assert response.status_code == 200, response.content
    body: dict[str, Any] = response.json()
    return body


def notifications(org: Any) -> int:
    with org_context(org):
        return Notification.objects.filter(title_key="notifications.companion_apps.failing").count()


def test_calls_feed_activity_and_repeated_failures_notify_once() -> None:
    registered()
    org, owner = org_and_owner()
    installation = install_app(org, owner)
    token = app_token(installation)
    assert activity(org, owner, installation)["health"]["state"] == "idle"
    assert call(token, "get", "/api/public/v1/accounts").status_code == 200
    body = activity(org, owner, installation)
    assert body["health"]["state"] == "healthy"
    assert body["calls"][0]["path"] == "/api/public/v1/accounts"
    assert body["calls"][0]["status_code"] == 200

    for _ in range(4):  # a scope it doesn't hold → 403, four times in a row
        assert call(token, "get", "/api/public/v1/tax-codes").status_code == 403
    body = activity(org, owner, installation)
    assert body["health"]["state"] == "failing" and body["health"]["failure_count"] == 4
    assert notifications(org) == 1  # once, not per failure

    call(token, "get", "/api/public/v1/accounts")  # recovered
    assert activity(org, owner, installation)["health"]["state"] == "healthy"
    with org_context(org):
        assert AppInstallation.objects.get().notified_at is None


def test_failing_webhook_turns_health_red(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(delivery, "TRANSPORT", [lambda *a: Outcome(500, "boom")])
    registered(webhooks=HOOKS)
    org, owner = org_and_owner()
    installation = install_app(org, owner)
    from datetime import timedelta

    from django.utils import timezone

    for n in range(3):
        with org_context(org), transaction.atomic():
            publish(org, "invoice.posted", key=f"invoice.posted:t22-{n}",
                    aggregate=("sales.invoice", f"i{n}"), payload={"invoice": f"i{n}"})  # fmt: skip
        fan_out()
        deliver_due(org, now=timezone.now() + timedelta(hours=n))
    body = activity(org, owner, installation)
    assert "failed" in {d["status"] for d in body["deliveries"]}
    assert body["health"]["state"] == "failing"
    assert notifications(org) == 1
