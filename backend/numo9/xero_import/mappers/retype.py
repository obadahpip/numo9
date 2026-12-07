"""Retyping rules (T-01-T16): proposals with their reasons on top of the CoA mapping.

Each rule adds a proposal (``kind``, ``from``, ``to``, ``reason``) to the account's mapping and
changes the suggested values; the person accepts, changes or skips the account's decision
(retypes are confirmed one by one, phase plan §3.1-5):

- **inventory** — a current asset named "Inventory" becomes an Inventory account (Numo9 tracks
  stock only on an Inventory-type account; REFINED's 1500, teardown §5.4);
- **intangible** — Goodwill, Incorporation / organization costs, R&D, Licences, Software,
  patents, trademarks, franchises typed Fixed Asset become intangible non-current assets;
- **pair** — an "Accum. Amort. – X" account is kept next to its asset X (``pair_with``): it
  follows X when X is retyped or renumbered;
- **renumber** — in a chart of 4-digit codes, Xero's 3-digit system codes (610, 800, 801, 803,
  820, 840, 860, 877, 960) get a 4-digit code: the Numo9 template's code for their role (C-01
  ``coa_ca_v1``: 610 → 1100, 800 → 2000, 820 → 2100, 960 → 3200…), or the next free code after it
  when the organisation already uses it; never a code another account keeps.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import AccountSubtype as S
from numo9.ledger.models import SystemRole as R
from numo9.ledger.template import get_template

from .coa import AccountMapping

_INVENTORY = re.compile(r"\binventor(y|ies)\b", re.IGNORECASE)
_INTANGIBLE = re.compile(
    r"\b(goodwill|incorporation|organi[sz]ation costs?|research|r\s*&\s*d|development costs?|"
    r"licen[cs]es?|software|patents?|trademarks?|franchises?|customer lists?)\b",
    re.IGNORECASE,
)
_PAIRED = re.compile(
    r"^accum(?:ulated|\.)?\s*(?:amort\w*|depr\w*)\.?\s*[-–:]?\s*(?:of\s+)?(.+)$", re.IGNORECASE
)
#: Base codes for system accounts without a template role.
FALLBACK_CODES: dict[str, str] = {"877": "2990"}


def _proposal(mapping: AccountMapping, kind: str, old: Any, new: Any, reason: str) -> None:
    mapping.source.setdefault("proposals", []).append(
        {"kind": kind, "from": old, "to": new, "reason": reason}
    )
    mapping.reasons.append(reason)


def role_codes() -> dict[str, str]:
    return {row.system_role: row.code for row in get_template().accounts if row.system_role}


def _free_code(start: str, taken: set[str]) -> str:
    code = int(start)
    while str(code) in taken:
        code += 1
    return str(code)


def apply_rules(mappings: list[AccountMapping]) -> list[AccountMapping]:
    by_name = {m.name.casefold(): m for m in mappings}
    for m in mappings:
        if m.subtype == S.CURRENT_ASSET and not m.system_role and _INVENTORY.search(m.name):
            _proposal(
                m,
                "retype",
                m.subtype,
                S.INVENTORY,
                _(
                    "Named “%(name)s” but typed Current Asset: Numo9 tracks stock only on an "
                    "Inventory account."
                )
                % {"name": m.name},
            )
            m.subtype, m.system_role = S.INVENTORY, R.INVENTORY
        elif m.subtype == S.FIXED_ASSET and _INTANGIBLE.search(m.name):
            _proposal(
                m,
                "retype",
                m.subtype,
                S.INTANGIBLE,
                _(
                    "%(name)s is an intangible asset, not a fixed (tangible) asset: it belongs "
                    "with the non-current intangibles (GIFI 1900–2178)."
                )
                % {"name": m.name},
            )
            m.subtype = S.INTANGIBLE
    for m in mappings:
        match = _PAIRED.match(m.name) if m.subtype == S.ACCUMULATED_AMORTISATION else None
        asset = by_name.get(match.group(1).strip().casefold()) if match else None
        if asset is not None:
            m.source["pair_with"] = asset.code
            if asset.subtype == S.INTANGIBLE:
                _proposal(
                    m,
                    "pair",
                    None,
                    asset.code,
                    _("Accumulated amortization of %(asset)s: kept next to %(code)s.")
                    % {"asset": asset.name, "code": asset.code},
                )
    lengths = Counter(len(m.code) for m in mappings if m.code.isdigit())
    if lengths and lengths.most_common(1)[0][0] == 4:
        taken = {m.code for m in mappings}
        codes = role_codes()
        for m in mappings:
            if not (m.code.isdigit() and len(m.code) == 3):
                continue
            start = codes.get(m.system_role) or FALLBACK_CODES.get(m.code) or f"{m.code}0"
            new = _free_code(start, taken)
            taken.add(new)
            _proposal(
                m,
                "renumber",
                m.code,
                new,
                _(
                    "A 3-digit Xero system code in a 4-digit chart: %(old)s becomes %(new)s so it "
                    "sorts with its section."
                )
                % {"old": m.code, "new": new},
            )
            m.code = new
    return mappings


def proposals_of(mapping: AccountMapping) -> list[dict[str, Any]]:
    return list(mapping.source.get("proposals", []))
