"""GIFI suggestion engine (T-01-T18): one GIFI code per imported account with a confidence.

Xero ships the Canadian chart with **no** GIFI mapping (teardown §5.5: 139 of 139 unmapped).
For every account mapping (T-01-T15 / T16), best first:

1. **role** — a system account takes the GIFI of the Numo9 template row with its role (AR → 1062,
   GST/HST payable → 2680…), confidence 0.99;
2. **template** — the Numo9 template (C-01 ``coa_ca_v1``) row of the same type family (contra
   accounts only with contra rows) whose name is closest (rapidfuzz: mean of ``token_set_ratio``
   and ``token_sort_ratio`` on normalised names — "&" read as "and", "Accum. Amort." as
   "accumulated amortization"); a template row with the **same code** counts 5 points more
   (code range); used at ≥ ``TEMPLATE_MIN`` — confidence = score / 100;
3. **rules** — G-07's keyword and type rules (``numo9.tax.gifi_suggest``): keyword 0.75, the
   sub-type's default 0.5.

``suggest_gifi(mappings)`` → ``GifiSuggestion`` per account and the **unmapped count** (accounts
without any suggestion — 0 when the rules cover every type); ``propose_gifi(batch, mappings)``
writes ``gifi`` decisions — the group the review can accept in bulk (T-01-T24).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from django.utils.translation import gettext as _
from rapidfuzz import fuzz

from numo9.ledger.models import SUBTYPE_TYPE
from numo9.ledger.template import TemplateAccount, get_template
from numo9.tax import gifi_suggest

from ..decisions import propose
from ..models import DecisionKind, ImportBatch
from .coa import AccountMapping

TEMPLATE_MIN = 75
CODE_BONUS = 5


def name_form(name: str) -> str:
    text = name.casefold().replace("&", " and ")
    text = re.sub(
        r"\baccum(?:ulated|\.)?\s*(?:amort\w*\.?|depr\w*\.?)", "accumulated amortization", text
    )
    text = re.sub(r"\b(licenses?)\b", "licences", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


@lru_cache(maxsize=1)
def _template() -> tuple[TemplateAccount, ...]:
    return tuple(row for row in get_template().accounts if row.gifi)


@dataclass(frozen=True)
class GifiSuggestion:
    xero_code: str
    gifi: str
    confidence: float
    rule: str  # role | template | keyword | type
    matched: str

    def as_suggestion(self) -> dict[str, Any]:
        return {
            "gifi": self.gifi,
            "confidence": round(self.confidence, 2),
            "rule": self.rule,
            "matched": self.matched,
        }


def _best_template(mapping: AccountMapping) -> tuple[TemplateAccount, float] | None:
    family = SUBTYPE_TYPE.get(mapping.subtype)
    target = name_form(mapping.name)
    best: tuple[TemplateAccount, float] | None = None
    contra = mapping.subtype == "accumulated_amortisation"
    for row in _template():
        if SUBTYPE_TYPE.get(row.subtype) != family:
            continue
        if (row.subtype == "accumulated_amortisation") != contra:
            continue  # a contra account only matches contra rows, and the other way round
        other = name_form(row.name)
        score = (fuzz.token_set_ratio(target, other) + fuzz.token_sort_ratio(target, other)) / 2
        if row.code == mapping.code:
            score += CODE_BONUS
        if (row.subtype == mapping.subtype) and score < 100:
            score += 1  # same sub-type breaks ties
        if best is None or score > best[1]:
            best = (row, min(score, 100.0))
    return best


def suggest_one(mapping: AccountMapping) -> GifiSuggestion | None:
    if mapping.system_role:
        row = next((r for r in _template() if r.system_role == mapping.system_role), None)
        if row is not None:
            return GifiSuggestion(mapping.xero_code, row.gifi, 0.99, "role", row.name)
    best = _best_template(mapping)
    if best is not None and best[1] >= TEMPLATE_MIN:
        row, score = best
        return GifiSuggestion(mapping.xero_code, row.gifi, score / 100, "template", row.name)
    rules = gifi_suggest.suggest(mapping.name, mapping.subtype)
    if rules:
        first = rules[0]
        confidence = 0.75 if first.rule != "type" else 0.5
        return GifiSuggestion(mapping.xero_code, first.code, confidence, first.rule, first.matched)
    return None


def suggest_gifi(mappings: Iterable[AccountMapping]) -> tuple[list[GifiSuggestion], int]:
    found: list[GifiSuggestion] = []
    unmapped = 0
    for mapping in mappings:
        suggestion = suggest_one(mapping)
        if suggestion is None:
            unmapped += 1
        else:
            found.append(suggestion)
    return found, unmapped


def reason_for(suggestion: GifiSuggestion) -> str:
    if suggestion.rule == "role":
        return _("System account: the GIFI of Numo9's %(name)s.") % {"name": suggestion.matched}
    if suggestion.rule == "template":
        return _("Closest Numo9 template account: %(name)s (%(score)d %% alike).") % {
            "name": suggestion.matched,
            "score": round(suggestion.confidence * 100),
        }
    if suggestion.rule == "keyword":
        return _("The name contains “%(word)s”.") % {"word": suggestion.matched}
    return _("The usual GIFI code for this kind of account.")


def propose_gifi(batch: ImportBatch, mappings: Iterable[AccountMapping]) -> tuple[list[Any], int]:
    suggestions, unmapped = suggest_gifi(mappings)
    decisions = [
        propose(batch, DecisionKind.GIFI, s.xero_code, s.as_suggestion(), reason_for(s))
        for s in suggestions
    ]
    return decisions, unmapped
