"""From a provider's result to the fields of a capture item (E-05-T04 … T13).

``analyse(result, organisation)`` → ``Proposal``: one ``Candidate`` per field name the review
screen shows (``FIELDS``), each with its value, confidence and region, plus the proposed lines and
notes. The steps, in order:

1. the provider's own named fields (a paid reader's) are taken as candidates (T04);
2. the Numo9 parsers (T06) read the printed lines for every field the provider didn't name —
   supplier name, BN, invoice number, date, currency, subtotal, GST / HST / QST / PST, total —
   and the item lines; the tax total is the sum of the tax amounts;
3. confidence per field (T07, ``scoring``): source quality × parser certainty, then the
   subtotal + tax = total cross-check;
4. supplier matching (T08, ``suppliers``): BN exact, else name similarity, else a create-supplier
   suggestion — needs the organisation's context (skipped without an organisation);
5. supplier hints (T12, ``hints``): the account (and tax code) the supplier's confirmed documents
   taught;
6. tax mapping (T09, ``taxmap``): the G-01 purchase code from the G-02 place of supply — starting
   from the supplier's hint — checked against the printed amounts;
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from . import parsers, scoring
from .providers.base import Candidate, ExtractionResult, Line

#: The fields of a capture item, in the order of the review form.
FIELDS: tuple[str, ...] = (
    "supplier",
    "supplier_name",
    "supplier_bn",
    "invoice_number",
    "date",
    "currency",
    "subtotal",
    "gst",
    "hst",
    "qst",
    "pst",
    "tax_total",
    "total",
    "account",
    "tax_code",
)
TAX_FIELDS: tuple[str, ...] = ("gst", "hst", "qst", "pst")


@dataclass
class Proposal:
    fields: dict[str, Candidate] = field(default_factory=dict)
    lines: list[dict[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def value(self, name: str) -> str:
        found = self.fields.get(name)
        return found.value if found else ""

    def amount(self, name: str) -> Decimal | None:
        text = self.value(name)
        try:
            return Decimal(text) if text else None
        except ArithmeticError:
            return None


def _candidate(name: str, found: parsers.Found | None) -> Candidate | None:
    if found is None or not found.value:
        return None
    line: Line | None = found.line
    return Candidate(
        name,
        found.value,
        found.certainty,
        line.box if line is not None else None,
        (found.raw or (line.text if line else ""))[:300],
    )


def parse(result: ExtractionResult) -> tuple[dict[str, Candidate], dict[str, Any]]:
    """The parsers over the printed lines (T06): candidates with the parsers' certainty."""
    lines = result.lines()
    language = parsers.language(lines)
    found: dict[str, parsers.Found | None] = {
        "supplier_name": parsers.supplier_name(lines),
        "supplier_bn": parsers.business_number(lines),
        "invoice_number": parsers.invoice_number(lines),
        "date": parsers.document_date(lines, language),
        "currency": parsers.currency(lines),
        "subtotal": parsers.subtotal(lines),
        "total": parsers.total(lines),
        **parsers.taxes(lines),
    }
    if not any(found.get(name) for name in ("subtotal", "total", "gst", "hst", "qst", "pst")):
        found["currency"] = None  # no amount: nothing to say about the currency
    out = {name: c for name, f in found.items() if (c := _candidate(name, f)) is not None}
    subtotal = found["subtotal"]
    extra = {
        "language": language,
        "lines": parsers.item_lines(lines, subtotal.line if subtotal else None),
        "signals": parsers.signals(lines, found["total"]),
        "province": parsers.province(lines),
        "qst_number": parsers.qst_number(lines),
        "due_date": parsers.due_date(lines, language),
    }
    return out, extra


def analyse(result: ExtractionResult, organisation: Any = None) -> Proposal:
    proposal = Proposal(notes=list(result.notes))
    for name, candidate in result.fields.items():
        if name in FIELDS and candidate.value:
            proposal.fields[name] = candidate
    parsed, extra = parse(result)
    for name, candidate in parsed.items():
        proposal.fields.setdefault(name, candidate)
    taxes = [proposal.amount(name) for name in TAX_FIELDS if proposal.value(name)]
    if "tax_total" not in proposal.fields and taxes:
        boxes = [proposal.fields[n].box for n in TAX_FIELDS if n in proposal.fields]
        proposal.fields["tax_total"] = Candidate(
            "tax_total",
            f"{sum((t for t in taxes if t is not None), Decimal('0')):.2f}",
            min(proposal.fields[n].confidence for n in TAX_FIELDS if n in proposal.fields),
            next((b for b in boxes if b is not None), None),
        )
    proposal.lines = extra["lines"]
    proposal.notes += extra["signals"]
    proposal.extra.update(extra)
    scoring.score(proposal, result)
    if organisation is not None:
        from . import suppliers

        found = suppliers.match(proposal)
        from . import hints, taxmap

        account = hints.apply(proposal, found.contact)
        taxmap.map_tax(
            proposal,
            organisation,
            supplier=found.contact,
            account=account,
            hint=hints.tax_key_for(found.contact),
        )
    return proposal
