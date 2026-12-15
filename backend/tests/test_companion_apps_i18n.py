"""W-02-T28 — EN/FR for every Numo9 apps screen; the manifest lint requires French texts.

Acceptance: no Numo9-apps message (Settings › Numo9 apps, the console registry, the directory
column) is missing or left in English in fr-CA; the backend's app messages (errors, consent
lists, scope texts) answer in French; a manifest without real French text fails the lint."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.test import Client
from django.utils import translation

from numo9.companion_apps import errors, french
from numo9.companion_apps.registry import lint
from numo9.companion_apps.seed import seed
from numo9.public_api.scopes import SCOPES
from tests.companion_app_helpers import manifest
from tests.public_api_helpers import org_and_owner

MESSAGES = Path(settings.BASE_DIR).parent / "frontend" / "messages"
NAMESPACES = ("numo9Apps.", "console.companionApps.", "console.shell.companionApps")
EXTRA = ("routes.settingsApps", "settings.nav.apps", "directory.col.apps", "directory.facet.app")
#: Messages that are legitimately the same in both languages.
SAME = {
    "console.companionApps.col.version",  # Version
    "console.companionApps.col.installs",  # Installations
    "console.companionApps.versions",  # Versions
    "console.companionApps.installations",  # Installations
    "console.companionApps.col.organisation",  # Organisation
    "numo9Apps.toastRegion",  # Notifications ({hotkey})
}


def flat(tree: dict[str, Any], prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in tree.items():
        if isinstance(value, dict):
            out.update(flat(value, f"{prefix}{key}."))
        else:
            out[f"{prefix}{key}"] = str(value)
    return out


def test_every_app_screen_message_has_real_french() -> None:
    en = flat(json.loads((MESSAGES / "en-CA.json").read_text(encoding="utf-8")))
    fr = flat(json.loads((MESSAGES / "fr-CA.json").read_text(encoding="utf-8")))
    ids = [k for k in en if k.startswith(NAMESPACES) or k in EXTRA]
    assert len(ids) > 130
    missing = [k for k in ids if k not in fr]
    untranslated = [k for k in ids if k in fr and fr[k] == en[k] and k not in SAME]
    assert missing == [] and untranslated == []


@pytest.mark.django_db
def test_backend_app_messages_answer_in_french() -> None:
    seed()
    org, owner = org_and_owner()
    browser = Client(headers={"Accept-Language": "fr-CA"})
    browser.force_login(owner)
    owner.locale = "fr-ca"
    owner.save()
    body = browser.get(f"/api/v1/o/{org.public_id}/apps/bank").json()
    assert body["name"] == "Numo9 Banque"
    assert body["stays_on_uninstall"][0].startswith("Tout ce que l'application a déjà créé")
    assert body["scopes"][1]["label"] == "Relevés bancaires — importation"
    with translation.override("fr-ca"):
        assert "forfait" in errors.NOT_IN_PACKAGE.text(app="Numo9 Banque")
        for scope in SCOPES.values():
            assert str(scope.description) != "", scope.name


@pytest.mark.django_db
def test_manifest_lint_requires_real_french() -> None:
    blank = manifest(name={"en": "Numo9 Bank", "fr": "   "})
    assert {(p.field, p.code) for p in lint(blank)} >= {("name.fr", french.FRENCH_MISSING)}
    copy = manifest()
    copy["description"] = {"en": "Same text", "fr": "Same text"}
    assert ("description.fr", french.FRENCH_UNTRANSLATED) in {(p.field, p.code) for p in lint(copy)}
    brand = manifest(name={"en": "Numo9 Commerce", "fr": "Numo9 Commerce"})
    assert lint(brand) == []  # a brand name may be the same in both languages
