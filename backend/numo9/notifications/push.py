"""Push payload of a notification (X-02-T43), in the recipient's language.

``push_payload(notification)`` → ``{"title", "body", "lang", "link", "tag"}``. The texts are
rendered from the notification registry (``texts.render``) in the recipient's language
(``User.locale``), never the sender's. They are cut to what lock screens show (title 65, body
178 characters, with "…"). No push provider is connected yet; this is the payload an adapter
sends (web push, APNs, FCM) and what ``tests/test_notifications_fr.py`` checks in French.
"""

from __future__ import annotations

from typing import Any

from numo9.i18n.locale import DEFAULT, normalise_locale

from .texts import render

TITLE_MAX = 65
BODY_MAX = 178


def _cut(text: str, limit: int) -> str:
    text = " ".join(text.split(" "))
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def push_payload(notification: Any, language: str | None = None) -> dict[str, Any]:
    recipient = getattr(notification, "recipient", None)
    lang = normalise_locale(language or getattr(recipient, "locale", None)) or DEFAULT
    title, body = render(notification.title_key, notification.body_params, lang)
    return {
        "title": _cut(title, TITLE_MAX),
        "body": _cut(body, BODY_MAX),
        "lang": lang,
        "link": notification.link or "",
        "tag": str(notification.public_id),
    }
