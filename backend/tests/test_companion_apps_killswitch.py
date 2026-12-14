"""W-02-T14 — kill switches: platform per app and per version, organisation per installation.

Acceptance: suspending blocks calls within one request and pauses webhooks; resuming restores
both."""

from __future__ import annotations

import pytest
from django.db import transaction

from numo9.audit.models import AuditEvent
from numo9.companion_apps import errors
from numo9.companion_apps.killswitch import resume, suspend, switch_app, switch_version
from numo9.companion_apps.services import install
from numo9.i18n.errors import CatalogueError
from numo9.public_api import delivery
from numo9.public_api.delivery import Outcome, deliver_due, fan_out
from numo9.public_api.events import publish
from numo9.tenancy.context import org_context
from tests.companion_app_helpers import app_token, call, install_app, registered
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db
HOOKS = [{"url": "https://hooks.numo9.ca/bank", "events": ["invoice.posted"]}]
ACCOUNTS = "/api/public/v1/accounts"


def _recorder(sent: list[str]) -> object:
    def send(url: str, *args: object) -> Outcome:
        sent.append(url)
        return Outcome(200)

    return send


def test_organisation_suspend_and_resume(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []
    monkeypatch.setattr(delivery, "TRANSPORT", [_recorder(sent)])
    registered(webhooks=HOOKS)
    org, owner = org_and_owner()
    token = app_token(install_app(org, owner))
    suspend(org, "bank", user=owner, reason="Checking a sync issue")
    assert call(token, "get", ACCOUNTS).status_code == 403
    with org_context(org), transaction.atomic():
        publish(org, "invoice.posted", key="invoice.posted:t14", aggregate=("sales.invoice", "i"),
                payload={"invoice": "i"})  # fmt: skip
    fan_out()
    assert deliver_due(org) == 0 and sent == []  # paused
    resume(org, "bank", user=owner)
    assert call(token, "get", ACCOUNTS).status_code == 200
    assert deliver_due(org) == 1 and sent == [HOOKS[0]["url"]]  # sent on resume
    with org_context(org):
        actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert {
        "companion_apps.installation.suspended",
        "companion_apps.installation.resumed",
    } <= actions
    with pytest.raises(CatalogueError) as raised:
        resume(org, "bank", user=owner)
    assert str(raised.value.get_codes()) == errors.NOT_SUSPENDED.code


def test_platform_switches_per_app_and_per_version() -> None:
    version = registered()
    org, owner = org_and_owner()
    token = app_token(install_app(org, owner))
    app = version.app
    switch_app(app, on=False, reason="Incident 42")
    assert call(token, "get", ACCOUNTS).status_code == 403
    other, owner2 = org_and_owner("Birch", "kim@birch.ca")
    with pytest.raises(CatalogueError):  # can't be installed while off
        install(other, "bank", user=owner2, consent=list(version.scopes))
    switch_app(app, on=True)
    assert call(token, "get", ACCOUNTS).status_code == 200
    switch_version(version, on=False)
    assert call(token, "get", ACCOUNTS).status_code == 403
    switch_version(version, on=True)
    assert call(token, "get", ACCOUNTS).status_code == 200
    assert AuditEvent.platform_events.filter(action="companion_apps.companionapp.updated").exists()
