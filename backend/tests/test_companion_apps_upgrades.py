"""W-02-T13 — version upgrades.

Acceptance: a new version that adds a scope leaves installations ``pending_consent`` on the old
version — the added scope is unusable before consent; accepting grants it; a version within the
granted scopes upgrades at once; past the retirement deadline the installation is suspended."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.companion_apps import errors
from numo9.companion_apps.models import AppInstallation, InstallStatus
from numo9.companion_apps.upgrades import RETIRED_REASON, accept_upgrade, enforce_retirement
from numo9.i18n.errors import CatalogueError
from numo9.tenancy.context import org_context
from tests.companion_app_helpers import app_token, call, install_app, registered
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db
V1: dict[str, Any] = {"scopes": ["accounting:read"], "feature_keys": []}
V2 = ["accounting:read", "tax:read"]


def load(org: Any) -> AppInstallation:
    with org_context(org):
        row: AppInstallation = AppInstallation.objects.select_related(
            "app_version", "pending_version"
        ).get()
        return row


def test_added_scope_is_unusable_before_consent() -> None:
    registered(**V1)
    org, owner = org_and_owner()
    install_app(org, owner)
    registered(version="1.1.0", scopes=V2, feature_keys=[])
    row = load(org)
    assert row.pending_version is not None
    assert row.pending_consent and row.pending_version.version == "1.1.0"
    assert row.app_version.version == "1.0.0" and row.granted_scopes == ["accounting:read"]
    token = app_token(row)
    response = call(token, "get", "/api/public/v1/tax-codes")
    assert response.status_code == 403 and response.json()["code"] == "scope_missing"
    assert call(token, "get", "/api/public/v1/accounts").status_code == 200  # old version runs

    with pytest.raises(CatalogueError) as raised:
        accept_upgrade(org, "bank", user=owner, consent=["accounting:read"])
    assert str(raised.value.get_codes()) == errors.CONSENT_REQUIRED.code
    accepted = accept_upgrade(org, "bank", user=owner, consent=V2)
    assert accepted.granted_scopes == V2 and not accepted.pending_consent
    assert call(app_token(accepted), "get", "/api/public/v1/tax-codes").status_code == 200
    with org_context(org):
        assert AuditEvent.objects.filter(action="companion_apps.installation.upgraded").exists()


def test_version_within_granted_scopes_upgrades_at_once() -> None:
    registered(scopes=V2, feature_keys=[])
    org, owner = org_and_owner()
    token = app_token(install_app(org, owner))
    registered(version="1.1.0", scopes=["accounting:read"], feature_keys=[])
    row = load(org)
    assert row.app_version.version == "1.1.0" and not row.pending_consent
    assert row.granted_scopes == ["accounting:read"]
    assert call(token, "get", "/api/public/v1/tax-codes").status_code == 403  # dropped at once


def test_retirement_deadline_suspends_and_accepting_resumes() -> None:
    registered(**V1)
    org, owner = org_and_owner()
    install_app(org, owner)
    registered(version="1.1.0", scopes=V2, feature_keys=[])
    assert enforce_retirement() == 0  # within the 30-day window
    assert enforce_retirement(timezone.now() + timedelta(days=31)) == 1
    row = load(org)
    assert row.status == InstallStatus.SUSPENDED and row.suspended_reason == RETIRED_REASON
    assert call(app_token(row), "get", "/api/public/v1/accounts").status_code == 403
    accepted = accept_upgrade(org, "bank", user=owner, consent=V2)
    assert accepted.status == InstallStatus.INSTALLED


def test_nothing_pending_is_refused() -> None:
    registered(**V1)
    org, owner = org_and_owner()
    install_app(org, owner)
    with pytest.raises(CatalogueError) as raised:
        accept_upgrade(org, "bank", user=owner, consent=["accounting:read"])
    assert str(raised.value.get_codes()) == errors.NO_PENDING_VERSION.code
