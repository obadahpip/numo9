"""W-02-T03 — ``CompanionApp`` and ``AppVersion``: platform records, audited in the platform log.

Acceptance: the migration applies; an app key is unique; the publisher can only be Numo9 (the
database refuses anything else); an approved manifest never changes."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.companion_apps.models import (
    AppStatus,
    AppVersion,
    CompanionApp,
    RegistryError,
    VersionStatus,
)
from tests.companion_app_helpers import manifest

pytestmark = pytest.mark.django_db


def make_app(key: str = "bank") -> CompanionApp:
    return CompanionApp.objects.create(
        key=key, name={"en": "Numo9 Bank", "fr": "Numo9 Banque"}, description={"en": "x", "fr": "y"}
    )


def test_app_key_is_unique() -> None:
    make_app()
    with pytest.raises(IntegrityError), transaction.atomic():
        CompanionApp._base_manager.bulk_create([CompanionApp(key="bank", name={"en": "Copy"})])


def test_publisher_is_always_numo9_in_the_database() -> None:
    app = make_app()
    assert app.publisher == "numo9" and app.product_code == "app.bank"
    with pytest.raises(IntegrityError), transaction.atomic():
        CompanionApp._base_manager.filter(pk=app.pk).update(publisher="acme")
    app.publisher = "acme"
    with pytest.raises(RegistryError):
        app.save()


def test_key_never_changes_and_must_be_valid() -> None:
    app = make_app()
    app.key = "bank2"
    with pytest.raises(RegistryError):
        app.save()
    with pytest.raises(RegistryError):
        CompanionApp(key="Bad Key", name={"en": "x"}).save()


def test_names_follow_the_language() -> None:
    app = make_app()
    assert app.display_name("fr-ca") == "Numo9 Banque"
    assert app.display_name("en-ca") == "Numo9 Bank"
    assert app.status == AppStatus.DRAFT


def test_version_once_per_app_and_approved_manifest_is_immutable() -> None:
    app = make_app()
    version = AppVersion.objects.create(
        app=app, version="1.0.0", manifest=manifest(), scopes=["accounting:read"]
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        AppVersion.objects.create(app=app, version="1.0.0", manifest=manifest())
    version.status = VersionStatus.APPROVED
    version.approved_at = timezone.now()
    version.save()
    assert app.latest_approved() == version
    version.manifest = {**manifest(), "icon": "other"}
    with pytest.raises(RegistryError):
        version.save()


def test_approved_needs_its_time_in_the_database() -> None:
    app = make_app()
    with pytest.raises(IntegrityError), transaction.atomic():
        AppVersion.objects.create(
            app=app, version="1.0.0", manifest=manifest(), status=VersionStatus.APPROVED
        )


def test_changes_are_in_the_platform_audit_log() -> None:
    app = make_app()
    app.status = AppStatus.AVAILABLE
    app.save()
    events = AuditEvent.platform_events.filter(
        action__startswith="companion_apps.companionapp"
    ).order_by("pk")
    actions = [e.action for e in events]
    assert actions[:2] == [
        "companion_apps.companionapp.created",
        "companion_apps.companionapp.updated",
    ]
    assert all(e.organisation_id is None for e in events)
