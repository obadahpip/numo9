"""Normalised payment statuses and the provider mapping table (P-06-T03).

Every provider speaks its own status words; Numo9 keeps six (``PaymentStatus``):

- ``initiated`` — the provider has the payment, nothing sent yet;
- ``submitted`` — sent to the CRA / Revenu Québec (or the bank file downloaded), not confirmed;
- ``confirmed`` — paid, with a confirmation number (final);
- ``failed`` — refused or returned (final);
- ``cancelled`` — cancelled before it was sent (final);
- ``needs_review`` — a status Numo9 doesn't know: a person looks before anything else happens.

``data/status_map.json`` holds the mapping per provider key (plus ``_common`` words every
provider may use); ``normalise(provider_key, raw)`` maps a raw status — **unknown → needs_review**,
never guessed (P-06 edge case "provider returns unknown status"). ``mapping_table()`` returns the
whole table for the docs and the route settings screen.
"""

from __future__ import annotations

import json
from enum import StrEnum
from functools import cache
from pathlib import Path

DATA = Path(__file__).with_name("data") / "status_map.json"


class PaymentStatus(StrEnum):
    INITIATED = "initiated"
    SUBMITTED = "submitted"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    NEEDS_REVIEW = "needs_review"


#: Statuses that never change again (the poller stops, P-06-T13).
FINAL: frozenset[PaymentStatus] = frozenset(
    {PaymentStatus.CONFIRMED, PaymentStatus.FAILED, PaymentStatus.CANCELLED}
)


def _key(raw: str) -> str:
    return " ".join((raw or "").split()).lower().replace(" ", "_").replace("-", "_")


@cache
def mapping_table() -> dict[str, dict[str, PaymentStatus]]:
    """``{provider_key: {raw: status}}`` from the data file (``_common`` merged into each)."""
    data = json.loads(DATA.read_text(encoding="utf-8"))
    common = {_key(raw): PaymentStatus(value) for raw, value in data.get("_common", {}).items()}
    table: dict[str, dict[str, PaymentStatus]] = {"_common": common}
    for provider, words in data.items():
        if provider.startswith("_"):
            continue
        table[provider] = {
            **common,
            **{_key(raw): PaymentStatus(value) for raw, value in words.items()},
        }
    return table


def normalise(provider_key: str, raw: str) -> PaymentStatus:
    """The normalised status of a provider's raw status; unknown → ``needs_review``."""
    table = mapping_table()
    words = table.get(provider_key, table["_common"])
    return words.get(_key(raw), PaymentStatus.NEEDS_REVIEW)


def is_final(status: str) -> bool:
    return status in FINAL
