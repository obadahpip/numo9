"""Diff of an edition against the edition in force before it (N-12-T07).

``diff_editions(edition, previous=None)`` lists **only what differs** — a changed value, a figure
the new edition adds or one it no longer has — as ``DiffEntry(section, key, field, old, new,
change)``, for the review step before activation (changed values highlighted).

``previous`` defaults to ``previous_edition(edition)``: the active / superseded edition in force on
the new edition's effective date (the one it would take over from), else the latest one starting
before it; with none, every figure is "added".

Rows are matched by what identifies them across years: brackets by **position** (the 2nd federal
bracket stays the 2nd when the thresholds are indexed), constants by code, statutory figures by
plan and code, claim codes by jurisdiction and code. Notes are not figures and never differ.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Any

from .editions import edition_document
from .models import PayrollEdition
from .parser import EditionDocument

CHANGED, ADDED, REMOVED = "changed", "added", "removed"


@dataclass(frozen=True)
class DiffEntry:
    section: str
    key: str
    field: str
    old: str | None
    new: str | None
    change: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def previous_edition(edition: PayrollEdition) -> PayrollEdition | None:
    candidates = (
        PayrollEdition.objects.in_force()
        .exclude(pk=edition.pk)
        .filter(effective_from__lte=edition.effective_from)
    )
    for candidate in candidates.order_by("-effective_from", "-activated_at"):
        if candidate.in_force_on(edition.effective_from):
            return candidate
    return candidates.order_by("-effective_from", "-activated_at").first()


def _text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def _rows(document: EditionDocument) -> dict[str, dict[str, dict[str, Any]]]:
    """section → row key → {field: value} of the compared fields."""
    sections: dict[str, dict[str, dict[str, Any]]] = {
        "federal": {},
        "provinces": {},
        "provincial_constants": {},
        "statutory": {},
        "misc": {},
        "claim_codes": {},
    }
    bracket_fields = ("lower", "upper", "rate", "constant")
    for n, fed in enumerate(document.federal, start=1):
        sections["federal"][f"bracket {n}"] = {f: getattr(fed, f) for f in bracket_fields}
    positions: dict[str, int] = {}
    for prov in document.provinces:
        positions[prov.jurisdiction] = positions.get(prov.jurisdiction, 0) + 1
        key = f"{prov.jurisdiction} bracket {positions[prov.jurisdiction]}"
        sections["provinces"][key] = {f: getattr(prov, f) for f in bracket_fields}
    for const in document.provincial_constants:
        sections["provincial_constants"][f"{const.jurisdiction} {const.code}"] = {
            "value": const.value
        }
    for stat in document.statutory:
        sections["statutory"][f"{stat.plan} {stat.code}"] = {"value": stat.value}
    for misc in document.misc:
        sections["misc"][misc.code] = {"value": misc.value}
    for claim in document.claim_codes:
        sections["claim_codes"][f"{claim.jurisdiction} code {claim.code}"] = {
            "claim_from": claim.claim_from,
            "claim_to": claim.claim_to,
            "tc": claim.tc,
        }
    return sections


def diff_documents(new: EditionDocument, old: EditionDocument | None) -> list[DiffEntry]:
    entries: list[DiffEntry] = []
    new_rows = _rows(new)
    old_rows = _rows(old) if old is not None else {s: {} for s in new_rows}
    for section, rows in new_rows.items():
        before = old_rows.get(section, {})
        for key, values in rows.items():
            if key not in before:
                entries.extend(
                    DiffEntry(section, key, f, None, _text(v), ADDED)
                    for f, v in values.items()
                    if v is not None
                )
                continue
            for name, value in values.items():
                previous = before[key].get(name)
                if previous != value:
                    entries.append(
                        DiffEntry(section, key, name, _text(previous), _text(value), CHANGED)
                    )
        for key, values in before.items():
            if key not in rows:
                entries.extend(
                    DiffEntry(section, key, f, _text(v), None, REMOVED)
                    for f, v in values.items()
                    if v is not None
                )
    return entries


def diff_editions(
    edition: PayrollEdition, previous: PayrollEdition | None = None
) -> list[DiffEntry]:
    base = previous if previous is not None else previous_edition(edition)
    return diff_documents(
        edition_document(edition), edition_document(base) if base is not None else None
    )
