"""W-02-T08 — the install service.

Acceptance: an installed app's token can call only the endpoints of its granted scopes; install
needs Owner/Admin, an available app, an entitled product (or an add-on price), full mode without
payment grace, and consent to exactly the version's scopes; consent is stored with the person
and the time; everything is audited."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.companion_apps import errors
from numo9.companion_apps.models import AppInstallation, AppStatus, Billing, CompanionApp
from numo9.companion_apps.registry import set_status
from numo9.companion_apps.services import install
from numo9.entitlements.models import SubscriptionStatus
from numo9.i18n.errors import CatalogueError
from numo9.jobs.models import OutboxEvent
from numo9.public_api.models import GrantKind
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember, OrganisationRole
from tests.companion_app_helpers import app_token, call, install_app, registered
from tests.entitlement_helpers import package, subscribe
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db
SCOPES = ["accounting:read", "bank_statements:write"]


def code_of(raised: pytest.ExceptionInfo[CatalogueError]) -> str:
    return str(raised.value.get_codes())


def test_installed_token_calls_only_granted_endpoints() -> None:
    registered()
    org, owner = org_and_owner()
    installation = install_app(org, owner)
    assert installation.granted_scopes == SCOPES
    assert installation.consent_by == owner and installation.consent_at is not None
    client = installation.oauth_client
    assert client.grant == GrantKind.CLIENT_CREDENTIALS and client.scopes == SCOPES
    token = app_token(installation)
    assert call(token, "get", "/api/public/v1/accounts").status_code == 200
    assert call(token, "get", "/api/public/v1/credential").json()["scopes"] == SCOPES
    for method, path in (
        ("get", "/api/public/v1/tax-codes"),
        ("post", "/api/public/v1/contacts"),
        ("get", "/api/public/v1/pay-runs"),
    ):
        response = call(token, method, path, {} if method == "post" else None)
        assert response.status_code == 403, (path, response.content)
        assert response.json()["code"] == "scope_missing"
    # The token never carries more than the granted scopes, even when asked.
    from django.test import Client

    asked = Client().post(
        "/oauth/token/",
        {
            "grant_type": "client_credentials",
            "client_id": installation.oauth_application.client_id,
            "client_secret": installation.client_secret,
            "scope": "accounting:read accounting:write",
        },
    )
    assert asked.status_code in (400, 401)


def test_install_is_audited_and_not_duplicated() -> None:
    registered()
    org, owner = org_and_owner()
    first = install_app(org, owner)
    again, created = install(org, "bank", user=owner, consent=SCOPES)
    assert again.pk == first.pk and created is False
    with org_context(org):
        assert AppInstallation.objects.count() == 1
        event = AuditEvent.objects.get(action="companion_apps.installation.installed")
    assert event.meta["scopes"] == SCOPES and event.actor_user_id == owner.pk


def test_only_owner_or_admin_installs() -> None:
    registered()
    org, _owner = org_and_owner()
    clerk = User.objects.create_user(email="clerk@maple.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=org, user=clerk, role=OrganisationRole.SALES)
    with pytest.raises(CatalogueError) as raised:
        install(org, "bank", user=clerk, consent=SCOPES)
    assert code_of(raised) == errors.NOT_ALLOWED.code


def test_consent_must_cover_exactly_the_version_scopes() -> None:
    registered()
    org, owner = org_and_owner()
    for consent in (None, [], ["accounting:read"], [*SCOPES, "accounting:write"]):
        with pytest.raises(CatalogueError) as raised:
            install(org, "bank", user=owner, consent=consent)
        assert code_of(raised) == errors.CONSENT_REQUIRED.code


def test_planned_and_switched_off_apps_are_not_installable() -> None:
    registered()
    org, owner = org_and_owner()
    app = CompanionApp.objects.get(key="bank")
    set_status(app, AppStatus.PLANNED)
    with pytest.raises(CatalogueError) as raised:
        install(org, "bank", user=owner, consent=SCOPES)
    assert code_of(raised) == errors.COMING_SOON.code
    set_status(app, AppStatus.AVAILABLE)
    app.refresh_from_db()
    app.disabled_at = timezone.now()
    app.save()
    with pytest.raises(CatalogueError) as raised:
        install(org, "bank", user=owner, consent=SCOPES)
    assert code_of(raised) == errors.NOT_AVAILABLE.code


@pytest.mark.parametrize("status", [SubscriptionStatus.PAST_DUE, SubscriptionStatus.READ_ONLY])
def test_grace_period_or_read_only_blocks_install(status: str) -> None:
    registered()
    org, owner = org_and_owner()
    fields = {"grace_until": timezone.now() + timedelta(days=3)}
    subscribe(org, package("growth", ["accounting", "app.bank"]), status, **fields)
    with pytest.raises(CatalogueError) as raised:
        install(org, "bank", user=owner, consent=SCOPES)
    assert code_of(raised) == errors.BILLING_BLOCKED.code
    assert "Settings › Subscription" in str(raised.value.detail)


def test_included_versus_addon_versus_not_in_package() -> None:
    registered()
    included, owner = org_and_owner()
    subscribe(included, package("growth", ["accounting", "app.bank"]))
    assert install_app(included, owner).billing == Billing.INCLUDED
    addon, owner2 = org_and_owner("Birch Ltd", "kim@birch.ca")
    subscribe(addon, package("starter", ["accounting"]))
    row = install_app(addon, owner2)
    assert row.billing == Billing.ADDON
    with org_context(addon):
        assert OutboxEvent.objects.filter(event_type="companion_app.addon.started").count() == 1
    app = CompanionApp.objects.get(key="bank")
    app.addon_price_monthly = None
    app.save()
    gated, owner3 = org_and_owner("Cedar Inc", "lee@cedar.ca")
    subscribe(gated, package("starter2", ["accounting"]))
    with pytest.raises(CatalogueError) as raised:
        install(gated, "bank", user=owner3, consent=SCOPES)
    assert code_of(raised) == errors.NOT_IN_PACKAGE.code
    assert "Numo9 Bank isn't included in your current package" in str(raised.value.detail)
