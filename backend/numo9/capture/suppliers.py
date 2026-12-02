"""Supplier matching (E-05-T08): who sent the document.

1. **Business Number** — the BN read from the document's GST/HST number (check digit verified)
   equals a contact's BN → that contact, exactly (``match = "bn"``, confidence 0.99). A merged
   contact leads to the contact it was merged into.
2. **Name similarity** — otherwise the printed name is compared with every live contact's name
   (``contacts.duplicates.name_key``: accents, case, punctuation and company forms such as Inc. /
   Ltd. / Ltée ignored) with rapidfuzz's token-set ratio: the best at ≥ 90 is the match
   (``match = "name"``, confidence ratio × 0.95 — 0.90+ only for near-identical names); suppliers
   win ties over other contacts.
3. **No match** — the closest names (≥ 60) are offered, with a **create-supplier suggestion**
   prefilled from the document: the printed name, the BN, the province and the QST number.

``match(proposal)`` sets the ``supplier`` field (the contact's public id; the review shows the
contact's name) and ``proposal.extra["supplier"]``: ``{match, contact, candidates, suggestion}``.
Runs in the organisation's context (scoped contacts).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from rapidfuzz import fuzz

from numo9.contacts.duplicates import name_key
from numo9.contacts.merge import resolve
from numo9.contacts.models import Contact, ContactRole

from .parsers import luhn_ok
from .providers.base import Candidate

if TYPE_CHECKING:
    from .analysis import Proposal

NAME_MATCH = 90.0
NAME_SUGGEST = 60.0
BN_CONFIDENCE = 0.99


@dataclass
class SupplierMatch:
    contact: Contact | None = None
    by: str = ""  # "bn" | "name" | ""
    score: float = 0.0
    candidates: list[dict[str, Any]] = field(default_factory=list)
    suggestion: dict[str, str] = field(default_factory=dict)

    def as_json(self) -> dict[str, Any]:
        return {
            "match": self.by,
            "contact": str(self.contact.public_id) if self.contact else None,
            "contact_name": self.contact.display_name if self.contact else "",
            "score": round(self.score, 1),
            "candidates": self.candidates,
            "suggestion": self.suggestion,
        }


def _live() -> Any:
    return Contact.objects.filter(deleted_at__isnull=True, merged_into__isnull=True)


def by_bn(bn: str) -> Contact | None:
    if not (bn and len(bn) == 9 and luhn_ok(bn)):
        return None
    hits = list(Contact.objects.filter(deleted_at__isnull=True, bn=bn).order_by("pk")[:5])
    resolved = {c.pk: c for c in (resolve(h) for h in hits)}
    if not resolved:
        return None
    ordered = sorted(resolved.values(), key=lambda c: (not c.is_supplier, c.pk))
    return ordered[0]


def similar(name: str, limit: int = 5) -> list[tuple[Contact, float]]:
    """Contacts whose name is like ``name``, best first (suppliers first among equals)."""
    wanted = name_key(name)
    if not wanted:
        return []
    scored = []
    for contact in _live().only("id", "public_id", "display_name", "legal_name", "roles", "bn"):
        best = max(
            fuzz.token_set_ratio(wanted, name_key(text))
            for text in (contact.display_name, contact.legal_name)
            if text
        )
        if best >= NAME_SUGGEST:
            scored.append((contact, float(best)))
    scored.sort(key=lambda item: (-item[1], not item[0].is_supplier, item[0].pk))
    return scored[:limit]


def suggestion(proposal: Proposal) -> dict[str, str]:
    extra = proposal.extra
    province = extra.get("province")
    qst = extra.get("qst_number")
    bn = proposal.value("supplier_bn")
    return {
        "display_name": proposal.value("supplier_name")[:200],
        "bn": bn if bn and luhn_ok(bn) else "",
        "province": getattr(province, "value", "") or "",
        "qst_number": getattr(qst, "value", "") or "",
        "roles": ContactRole.SUPPLIER,
    }


def find(proposal: Proposal) -> SupplierMatch:
    bn = proposal.value("supplier_bn")
    contact = by_bn(bn)
    if contact is not None:
        return SupplierMatch(contact, "bn", 100.0)
    name = proposal.value("supplier_name")
    found = similar(name) if name else []
    if found and found[0][1] >= NAME_MATCH:
        return SupplierMatch(found[0][0], "name", found[0][1])
    return SupplierMatch(
        candidates=[
            {"id": str(c.public_id), "name": c.display_name, "score": round(s, 1)} for c, s in found
        ],
        suggestion=suggestion(proposal) if name or bn else {},
    )


def match(proposal: Proposal) -> SupplierMatch:
    """Find the supplier and put it on the proposal (module docstring)."""
    found = find(proposal)
    proposal.extra["supplier"] = found.as_json()
    proposal.extra["supplier_match"] = found
    if found.contact is None:
        return found
    confidence = BN_CONFIDENCE if found.by == "bn" else min(0.99, found.score / 100 * 0.95)
    printed = proposal.fields.get("supplier_name")
    proposal.fields["supplier"] = Candidate(
        "supplier",
        str(found.contact.public_id),
        confidence,
        printed.box if printed else None,
        found.contact.display_name,
    )
    proposal.extra.setdefault("sources", {})["supplier"] = "match"
    if found.by == "bn" and printed is not None:
        # the BN confirms who sent it: the printed name is as good as the match
        proposal.fields["supplier_name"] = Candidate(
            "supplier_name",
            printed.value,
            max(printed.confidence, BN_CONFIDENCE),
            printed.box,
            printed.raw_text,
        )
    return found
