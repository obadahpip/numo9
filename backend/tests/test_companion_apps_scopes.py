"""W-02-T07 — the scope validator of manifests.

Acceptance: an unknown scope is rejected with a field error; write scopes need a matching write
feature key of the app's product; feature keys and webhook events are checked against the
catalogues; registration refuses what the validator refuses."""

from __future__ import annotations

import pytest

from numo9.companion_apps import scopes
from numo9.companion_apps.manifest import ManifestInvalid
from numo9.companion_apps.models import CompanionApp
from numo9.companion_apps.registry import lint, register
from tests.companion_app_helpers import manifest

pytestmark = pytest.mark.django_db


def codes(data: dict[str, object]) -> dict[str, str]:
    return {p.field: p.code for p in lint(data)}


def test_bank_manifest_passes() -> None:
    assert lint(manifest()) == []


def test_unknown_scope_is_a_field_error() -> None:
    found = lint(manifest(scopes=["accounting:read", "ledger:delete"]))
    assert [(p.field, p.code) for p in found] == [("scopes.2", scopes.UNKNOWN_SCOPE)]
    assert "ledger:delete" in found[0].message
    with pytest.raises(ManifestInvalid):
        register(manifest(scopes=["ledger:delete"]))
    assert not CompanionApp.objects.exists()


def test_write_scope_needs_a_write_feature_key() -> None:
    assert codes(manifest(feature_keys=["app.bank.statements.read"])) == {
        "scopes.2": scopes.WRITE_NEEDS_FEATURE
    }
    assert lint(manifest(scopes=["accounting:read"], feature_keys=[])) == []


def test_feature_keys_belong_to_the_app_product() -> None:
    found = codes(manifest(feature_keys=["app.bank.statements.write", "app.commerce.orders.write"]))
    assert found == {"feature_keys.2": scopes.FEATURE_PRODUCT}


def test_webhook_events_come_from_the_catalogue() -> None:
    hooks = [{"url": "https://hooks.numo9.ca/bank", "events": ["invoice.posted", "invoice.eaten"]}]
    assert codes(manifest(webhooks=hooks)) == {"webhooks.1.events.2": scopes.UNKNOWN_EVENT}


def test_covered_rule() -> None:
    assert scopes.covered(["accounting:read"], ["accounting:read", "files:write"])
    assert not scopes.covered(["accounting:write"], ["accounting:read"])
