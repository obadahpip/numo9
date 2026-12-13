"""W-02-T04 — ``AppInstallation``: an organisation record (row-level security) with at most one
active installation per organisation and app.

Acceptance: a second active installation of the same app in the same organisation violates the
database constraint; after an uninstall a new one is allowed and the old row stays."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction

from numo9.companion_apps.models import AppInstallation, InstallStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.companion_app_helpers import registry_app

pytestmark = pytest.mark.django_db


def install(org: Organisation, app: object, **fields: object) -> AppInstallation:
    with org_context(org):
        row = AppInstallation(
            organisation=org,
            app=app,
            app_version=app.latest_approved(),  # type: ignore[attr-defined]
            granted_scopes=["accounting:read"],
            **fields,
        )
        row.save()
        return row


def test_second_active_install_violates_the_constraint() -> None:
    org = Organisation.objects.create(name="Maple")
    app = registry_app()
    install(org, app)
    with pytest.raises(IntegrityError), transaction.atomic():
        install(org, app)
    with pytest.raises(IntegrityError), transaction.atomic():
        install(org, app, status=InstallStatus.SUSPENDED)


def test_uninstalled_row_allows_a_new_installation_and_stays() -> None:
    org = Organisation.objects.create(name="Maple")
    app = registry_app()
    first = install(org, app)
    with org_context(org):
        first.status = InstallStatus.UNINSTALLED
        first.save()
        second = install(org, app)
        assert AppInstallation.objects.filter(app=app).count() == 2
    assert first.is_active is False and second.is_active is True


def test_other_organisations_and_apps_are_independent() -> None:
    a, b = Organisation.objects.create(name="A"), Organisation.objects.create(name="B")
    bank, receipts = registry_app("bank"), registry_app("receipts")
    install(a, bank)
    install(b, bank)
    install(a, receipts)
    with org_context(a):
        assert AppInstallation.objects.count() == 2
    with org_context(b):
        assert AppInstallation.objects.count() == 1


def test_secret_is_encrypted_and_masked_in_the_audit_log() -> None:
    from django.db import connection

    from numo9.audit.models import AuditEvent

    org = Organisation.objects.create(name="Maple")
    row = install(org, registry_app(), client_secret="s3cret-value")  # noqa: S106 — a test value
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT client_secret FROM companion_apps_appinstallation WHERE id = %s", [row.pk]
        )
        stored = cursor.fetchone()
    assert stored is None or "s3cret-value" not in str(stored[0])
    with org_context(org):
        event = AuditEvent.objects.get(action="companion_apps.appinstallation.created")
    assert "s3cret-value" not in str(event.changes)
