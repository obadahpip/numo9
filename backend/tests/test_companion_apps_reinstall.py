"""W-02-T12 — re-install idempotency and re-consent.

Acceptance: re-installing grants only the new version's scopes (consent to them is required);
the history shows both installations; installing twice while active returns the same one."""

from __future__ import annotations

import pytest

from numo9.companion_apps import errors
from numo9.companion_apps.models import CompanionApp, InstallStatus
from numo9.companion_apps.services import history, install, uninstall
from numo9.i18n.errors import CatalogueError
from tests.companion_app_helpers import app_token, call, install_app, registered
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db
V2 = ["accounting:read"]  # 1.1.0 drops bank_statements:write


def test_reinstall_grants_only_the_new_version_scopes_and_keeps_history() -> None:
    registered()
    org, owner = org_and_owner()
    first = install_app(org, owner)
    old_token = app_token(first)
    uninstall(org, "bank", user=owner)
    registered(version="1.1.0", scopes=V2, feature_keys=[])
    with pytest.raises(CatalogueError) as raised:  # the old consent doesn't carry over
        install(org, "bank", user=owner, consent=list(first.granted_scopes))
    assert str(raised.value.get_codes()) == errors.CONSENT_REQUIRED.code
    second, created = install(org, "bank", user=owner, consent=V2)
    assert created and second.pk != first.pk
    assert second.granted_scopes == V2 and second.app_version.version == "1.1.0"
    assert call(app_token(second), "get", "/api/public/v1/credential").json()["scopes"] == V2
    assert call(old_token, "get", "/api/public/v1/accounts").status_code == 401
    rows = history(org, CompanionApp.objects.get(key="bank"))
    assert [r.pk for r in rows] == [second.pk, first.pk]
    assert [r.status for r in rows] == [InstallStatus.INSTALLED, InstallStatus.UNINSTALLED]
    assert rows[1].app_version.version == "1.0.0"


def test_installing_while_active_is_idempotent() -> None:
    registered()
    org, owner = org_and_owner()
    first = install_app(org, owner)
    for _ in range(3):
        again, created = install(org, "bank", user=owner, consent=list(first.granted_scopes))
        assert (again.pk, created) == (first.pk, False)
    assert len(history(org, CompanionApp.objects.get(key="bank"))) == 1
