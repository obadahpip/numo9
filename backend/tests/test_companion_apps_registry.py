"""W-02-T06 — the registration service and ``manage.py register_companion_app``.

Acceptance: registering the Numo9 Bank manifest creates an approved version (the app becomes
available, its product active with the manifest's feature keys); a third-party manifest is
refused; re-registering the same version is idempotent, a changed manifest under the same
version is refused; a new approved version retires the previous one with a deadline."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from numo9.catalogue.models import FeatureKey, Product, ProductStatus
from numo9.companion_apps import registry
from numo9.companion_apps.manifest import THIRD_PARTY, ManifestInvalid
from numo9.companion_apps.models import AppStatus, AppVersion, CompanionApp, VersionStatus
from tests.companion_app_helpers import MANIFESTS, manifest

pytestmark = pytest.mark.django_db


def test_command_registers_numo9_bank_as_an_approved_version() -> None:
    out = StringIO()
    call_command("register_companion_app", str(MANIFESTS / "bank.json"), stdout=out)
    assert "bank 1.0.0: approved" in out.getvalue()
    app = CompanionApp.objects.get(key="bank")
    version = AppVersion.objects.get(app=app)
    assert version.status == VersionStatus.APPROVED and version.approved_at is not None
    assert version.scopes == ["accounting:read", "bank_statements:write"]
    assert app.status == AppStatus.AVAILABLE and app.publisher == "numo9"
    assert Product.objects.get(code="app.bank").status == ProductStatus.ACTIVE
    assert FeatureKey.objects.filter(key="app.bank.statements.write").exists()


def test_draft_flag_and_later_approval() -> None:
    call_command(
        "register_companion_app", str(MANIFESTS / "bank.json"), "--draft", stdout=StringIO()
    )
    version = AppVersion.objects.get(app__key="bank")
    assert version.status == VersionStatus.DRAFT
    assert CompanionApp.objects.get(key="bank").status == AppStatus.DRAFT
    registry.approve_version(version)
    assert CompanionApp.objects.get(key="bank").status == AppStatus.AVAILABLE


def test_third_party_manifest_is_refused_and_nothing_stored(tmp_path: Path) -> None:
    path = tmp_path / "acme.json"
    path.write_text(json.dumps(manifest(publisher="acme")))
    with pytest.raises(CommandError, match="Only Numo9-owned apps can be registered"):
        call_command("register_companion_app", str(path), stdout=StringIO())
    with pytest.raises(ManifestInvalid) as raised:
        registry.register(manifest(publisher="acme"), approve=True)
    assert raised.value.problems[0].code == THIRD_PARTY
    assert not CompanionApp.objects.exists()


def test_same_version_is_idempotent_and_a_changed_one_refused() -> None:
    first = registry.register(manifest(), approve=True)
    again = registry.register(manifest(), approve=True)
    assert again.pk == first.pk
    with pytest.raises(ManifestInvalid) as raised:
        registry.register(manifest(icon="other"))
    assert raised.value.problems[0].code == registry.VERSION_EXISTS


def test_new_version_retires_the_previous_with_a_deadline() -> None:
    first = registry.register(manifest(), approve=True)
    second = registry.register(manifest(version="1.1.0"), approve=True)
    first.refresh_from_db()
    assert first.status == VersionStatus.RETIRED and first.retire_deadline is not None
    assert first.retired_at is not None
    assert (first.retire_deadline - first.retired_at).days == 30
    assert CompanionApp.objects.get(key="bank").latest_approved() == second


def test_planned_manifest_and_status_changes() -> None:
    registry.register(
        manifest(
            key="commerce",
            product_key="app.commerce",
            status="planned",
            scopes=["accounting:read"],
            feature_keys=[],
            name={"en": "Numo9 Commerce", "fr": "Numo9 Commerce"},
        ),
        approve=True,
    )
    app = CompanionApp.objects.get(key="commerce")
    assert app.status == AppStatus.PLANNED
    assert Product.objects.get(code="app.commerce").status == ProductStatus.PLANNED
    registry.set_status(app, AppStatus.RETIRED)
    assert Product.objects.get(code="app.commerce").status == ProductStatus.RETIRED


def test_approving_twice_is_refused() -> None:
    version = registry.register(manifest(), approve=True)
    with pytest.raises(ManifestInvalid):
        registry.approve_version(version)
