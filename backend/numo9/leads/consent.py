"""Consent wording shown on the website's lead forms (Q-02-T02, CASL).

What a visitor agreed to is stored on the lead as the box state, the time and the **version** of
the wording (``Lead.consent_text_version``) — never the wording itself, which lives here so every
stored version can be shown again exactly. A changed wording is a new version: add it, never edit
an existing entry (old leads keep pointing at what they actually saw).
"""

from __future__ import annotations

from dataclasses import dataclass

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class ConsentText:
    version: str
    #: Express consent to the Numo9 newsletter (CASL: commercial electronic messages).
    newsletter: Promise
    #: Optional "product news" box on the contact, demo and partner forms.
    marketing: Promise


CONSENT_TEXTS: dict[str, ConsentText] = {
    "2026-12-v1": ConsentText(
        version="2026-12-v1",
        newsletter=_(
            "Yes, send me the Numo9 newsletter (about one email a month). I can unsubscribe at any "
            "time."
        ),
        marketing=_(
            "Send me Numo9 product news and offers by email. I can unsubscribe at any time."
        ),
    ),
}

#: The version the website shows today.
CURRENT_VERSION = "2026-12-v1"


def current() -> ConsentText:
    return CONSENT_TEXTS[CURRENT_VERSION]
