"""Confidence per field (E-05-T07): source quality × parser certainty, then the cross-checks.

1. **Parser certainty** — how sure the pattern is (``parsers``: a labelled ISO date 0.97, an
   ambiguous ``05/11/2026`` 0.5 or 0.6, a BN whose check digit fails 0.4…), or the provider's own
   confidence for a field it named.
2. **Source quality** (fields the Numo9 parsers read) — a PDF text layer is exact (1.0); OCR text
   counts as good as its weakest word on the field's line (Tesseract's confidence), else the
   page's mean: ``score = certainty × (0.6 + 0.4 × quality)``. A clean OCR read (0.95) keeps a
   0.95-certain field High (0.93); a poor one (0.5) brings it to Medium (0.76).
3. **Totals cross-check** — when subtotal, tax and total are all read:
   - ``subtotal + tax = total`` (to the cent): three independent numbers agree, so each amount is
     at least 0.95 (High);
   - they disagree: subtotal, every tax amount, the tax total and the total are **halved** (Low,
     red) and the item gets the note ``totals_mismatch`` with the sum — the review screen says
     "50.00 + 6.50 ≠ 57.50";
   - one of the three is missing: worked out from the other two (``derived``, 0.75 — Medium).

``score(proposal, result)`` rewrites the proposal's candidates and sets ``proposal.extra["checks"]``
(``{"totals": "ok" | "mismatch" | "incomplete", "sum": …}``).
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from .models import FieldSource
from .providers.base import TEXT_LAYER, Candidate, ExtractionResult

if TYPE_CHECKING:
    from .analysis import Proposal

TAXES = ("gst", "hst", "qst", "pst")
AMOUNTS = ("subtotal", *TAXES, "tax_total", "total")
AGREED = 0.95
DERIVED = 0.75
CENT = Decimal("0.01")


def quality_of(candidate: Candidate, result: ExtractionResult) -> float:
    """How trustworthy the text under a candidate is (module docstring, step 2)."""
    if result.source == TEXT_LAYER:
        return 1.0
    box = candidate.box
    if box is not None:
        near = [
            w.confidence
            for w in result.words
            if w.box.page == box.page
            and w.box.y0 >= box.y0 - 0.002
            and w.box.y1 <= box.y1 + 0.002
            and w.box.x0 >= box.x0 - 0.002
            and w.box.x1 <= box.x1 + 0.002
        ]
        if near:
            return min(near)
    return result.quality


def source_score(certainty: float, quality: float) -> float:
    return max(0.0, min(1.0, certainty * (0.6 + 0.4 * quality)))


def _amount(proposal: Proposal, name: str) -> Decimal | None:
    return proposal.amount(name)


def _set(proposal: Proposal, name: str, confidence: float) -> None:
    proposal.fields[name] = replace(proposal.fields[name], confidence=confidence)


def cross_check(proposal: Proposal) -> dict[str, Any]:
    subtotal = _amount(proposal, "subtotal")
    total = _amount(proposal, "total")
    tax = _amount(proposal, "tax_total")
    sources = proposal.extra.setdefault("sources", {})
    present = [n for n in AMOUNTS if n in proposal.fields]
    if subtotal is not None and tax is not None and total is not None:
        if abs(subtotal + tax - total) < CENT:
            for name in present:
                _set(proposal, name, max(proposal.fields[name].confidence, AGREED))
            return {"totals": "ok"}
        for name in present:
            _set(proposal, name, proposal.fields[name].confidence * 0.5)
        proposal.notes.append("totals_mismatch")
        return {
            "totals": "mismatch",
            "subtotal": f"{subtotal:.2f}",
            "tax_total": f"{tax:.2f}",
            "total": f"{total:.2f}",
            "sum": f"{subtotal + tax:.2f}",
        }
    if subtotal is None and tax is not None and total is not None:
        proposal.fields["subtotal"] = Candidate("subtotal", f"{total - tax:.2f}", DERIVED)
        sources["subtotal"] = FieldSource.DERIVED
    elif total is None and subtotal is not None and tax is not None:
        proposal.fields["total"] = Candidate("total", f"{subtotal + tax:.2f}", DERIVED)
        sources["total"] = FieldSource.DERIVED
    return {"totals": "incomplete"}


def score(proposal: Proposal, result: ExtractionResult) -> Proposal:
    named = set(result.fields)
    for name, candidate in list(proposal.fields.items()):
        if candidate.box is None or name in named:
            # a value without a region keeps its certainty (a default, a sum); a provider's own
            # confidence already counts its reading
            continue
        quality = quality_of(candidate, result)
        _set(proposal, name, source_score(candidate.confidence, quality))
    proposal.extra["checks"] = cross_check(proposal)
    return proposal
