"""W-02-T11 — the uninstall service.

Acceptance: after uninstall the token answers 401 on the very next request; webhook deliveries
are 0; records the app created remain; an add-on ends through the outbox; it is audited; only
Owner/Admin can uninstall."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import transaction
from oauth2_provider.models import AccessToken, Application

from numo9.audit.models import AuditEvent
from numo9.companion_apps import errors
from numo9.companion_apps.billing import process_addon_events
from numo9.companion_apps.models import AppInstallation, Billing, InstallStatus
from numo9.companion_apps.services import uninstall
from numo9.contacts.models import Contact
from numo9.i18n.errors import CatalogueError
from numo9.jobs.models import OutboxEvent
from numo9.public_api import delivery
from numo9.public_api.delivery import Outcome, deliver_due, fan_out
from numo9.public_api.events import publish
from numo9.public_api.models import WebhookEndpoint
from numo9.tenancy.context import org_context
from tests.companion_app_helpers import app_token, call, install_app, registered
from tests.entitlement_helpers import package, subscribe
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db
WRITER: dict[str, Any] = {
    "scopes": ["accounting:read", "accounting:write"],
    "feature_keys": ["app.bank.statements.write"],
    "webhooks": [{"url": "https://hooks.numo9.ca/bank", "events": ["invoice.posted"]}],
}


def _recorder(sent: list[str]) -> object:
    def send(url: str, *args: object) -> Outcome:
        sent.append(url)
        return Outcome(200)

    return send


def test_uninstall_revokes_everything_at_once_and_keeps_the_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[str] = []
    monkeypatch.setattr(delivery, "TRANSPORT", [_recorder(sent)])
    registered(**WRITER)
    org, owner = org_and_owner()
    installation = install_app(org, owner)
    token = app_token(installation)
    made = call(
        token,
        "post",
        "/api/public/v1/contacts",
        {"display_name": "Spruce Supplies", "roles": ["supplier"]},
    )
    assert made.status_code == 201, made.content
    application_id = installation.oauth_application_id

    uninstall(org, "bank", user=owner)

    response = call(token, "get", "/api/public/v1/accounts")
    assert response.status_code == 401, response.content
    assert not AccessToken.objects.filter(application_id=application_id).exists()
    assert not Application.objects.filter(pk=application_id).exists()
    with org_context(org):
        row = AppInstallation.objects.get()
        assert row.status == InstallStatus.UNINSTALLED and row.uninstalled_by == owner
        assert row.client_secret == "" and row.oauth_application_id is None
        assert Contact.objects.filter(display_name="Spruce Supplies").exists()  # data stays
        assert not WebhookEndpoint.objects.filter(deleted_at__isnull=True).exists()
        event = AuditEvent.objects.get(action="companion_apps.installation.uninstalled")
        assert event.meta["webhooks_removed"] == 1 and event.meta["tokens_revoked"] >= 1
        publish_event(org)
    fan_out()
    assert deliver_due(org) == 0 and sent == []


def publish_event(org: object) -> None:
    with transaction.atomic():
        publish(
            org,
            "invoice.posted",
            key="invoice.posted:t11",
            aggregate=("sales.invoice", "inv-t11"),
            payload={"invoice": "inv-t11"},
        )


def test_addon_ends_through_the_outbox_and_zero_price_needs_no_stripe() -> None:
    registered()
    org, owner = org_and_owner()
    subscribe(org, package("starter", ["accounting"]))
    installation = install_app(org, owner)
    assert installation.billing == Billing.ADDON
    uninstall(org, "bank", user=owner)
    with org_context(org):
        types = list(OutboxEvent.objects.order_by("pk").values_list("event_type", flat=True))
    assert types[-2:] == ["companion_app.addon.started", "companion_app.addon.ended"]
    assert process_addon_events() == {"applied": 2, "waiting": 0}
    with org_context(org):
        assert not OutboxEvent.objects.filter(
            event_type__startswith="companion_app.", dispatched_at__isnull=True
        ).exists()


def test_paid_addon_waits_for_billing_without_a_handler() -> None:
    registered(addon_price_monthly="9.00")
    org, owner = org_and_owner()
    subscribe(org, package("starter", ["accounting"]))
    install_app(org, owner)
    assert process_addon_events() == {"applied": 0, "waiting": 1}


def test_uninstall_rules() -> None:
    registered()
    org, owner = org_and_owner()
    with pytest.raises(CatalogueError) as raised:
        uninstall(org, "bank", user=owner)
    assert str(raised.value.get_codes()) == errors.NOT_INSTALLED.code
    install_app(org, owner)
    from numo9.accounts.models import User
    from numo9.tenancy.models import OrganisationMember

    clerk = User.objects.create_user(email="c@maple.ca", name="C")
    OrganisationMember.objects.create(organisation=org, user=clerk, role="sales")
    with pytest.raises(CatalogueError) as raised:
        uninstall(org, "bank", user=clerk)
    assert str(raised.value.get_codes()) == errors.NOT_ALLOWED.code


def test_incident_command_revokes_one_installation() -> None:
    from io import StringIO

    from django.core.management import call_command

    registered()
    org, owner = org_and_owner()
    installation = install_app(org, owner)
    token = app_token(installation)
    call_command(
        "revoke_installation", str(installation.public_id), reason="leak", stdout=StringIO()
    )
    assert call(token, "get", "/api/public/v1/accounts").status_code == 401
    with org_context(org):
        event = AuditEvent.objects.get(action="companion_apps.installation.uninstalled")
    assert event.meta["reason"] == "incident: leak"
