"""PII scrubbing of support requests (T-05H-T05): nothing a reporter types reaches the database,
GitHub or a log with a SIN, a bank account or a card number in it.

``scrub_request_text`` applies the platform scrubber (``numo9.security.scrubbing.scrub_text``:
SINs — ``ddd-ddd-ddd``/``ddd ddd ddd`` or 9 digits passing Luhn —, card numbers of 13–19 digits
passing Luhn, Canadian transit-institution-account numbers, tokens and passwords) and then the
support-specific rule for bare bank account numbers: 7–12 digits written after an account word
("account", "acct", "compte", "chequing", "savings", "épargne", "chèques"), which have no shape of
their own. ``scrub_context`` scrubs the technical context by key and by shape.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from numo9.security.scrubbing import REDACTED, scrub, scrub_text

_ACCOUNT_WORD = (
    r"(?:account|acct|a/c|compte|chequing|checking|savings|épargne|epargne|chèques|cheques|"
    r"bank|banque|transit|institution)"
)
_BARE_ACCOUNT = re.compile(
    rf"(?i)(\b{_ACCOUNT_WORD}\b[^\d\n]{{0,25}})(\d(?:[ -]?\d){{6,11}})(?![\d])"
)


def scrub_request_text(text: str) -> str:
    cleaned = scrub_text(text or "")
    return _BARE_ACCOUNT.sub(lambda m: m.group(1) + REDACTED, cleaned)


def scrub_context(context: Mapping[str, Any]) -> dict[str, Any]:
    cleaned = scrub(dict(context))
    return {
        key: scrub_request_text(value) if isinstance(value, str) else value
        for key, value in cleaned.items()
    }
