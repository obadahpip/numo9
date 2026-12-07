"""Q-02-T07 — the consent wording the website's lead forms show is the wording the server records
as ``consent_text_version`` (CASL proof): frontend messages (EN / FR) equal the backend's
current version, and the forms send that version."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from django.utils import translation

from numo9.leads import consent

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def _message(locale: str, key: str) -> str:
    node = json.loads((FRONTEND / "messages" / f"{locale}.json").read_text(encoding="utf-8"))
    for part in key.split("."):
        node = node[part]
    assert isinstance(node, str)
    return node


@pytest.mark.parametrize(("locale", "language"), [("en-CA", "en-ca"), ("fr-CA", "fr-ca")])
def test_frontend_consent_wording_matches_the_current_version(locale: str, language: str) -> None:
    with translation.override(language):
        newsletter, marketing = str(consent.current().newsletter), str(consent.current().marketing)
    assert _message(locale, "web.leads.consentNewsletter") == newsletter
    assert _message(locale, "web.leads.consentMarketing") == marketing


def test_forms_send_the_current_version() -> None:
    source = (FRONTEND / "src" / "web" / "leads" / "api.ts").read_text(encoding="utf-8")
    match = re.search(r'CONSENT_VERSION = "([^"]+)"', source)
    assert match is not None and match.group(1) == consent.CURRENT_VERSION
