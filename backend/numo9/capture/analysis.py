"""From a provider's result to the fields of a capture item (E-05-T04 … T13).

``analyse(result, organisation)`` → ``Proposal``: one ``Candidate`` per field name the review
screen shows (``FIELDS``), each with its value, confidence and region, plus the proposed lines and
notes. The steps, in order:

1. the provider's own named fields (a paid reader's) are taken as candidates (T04);
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .providers.base import Candidate, ExtractionResult

#: The fields of a capture item, in the order of the review form.
FIELDS: tuple[str, ...] = (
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
)


@dataclass
class Proposal:
    fields: dict[str, Candidate] = field(default_factory=dict)
    lines: list[dict[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def value(self, name: str) -> str:
        found = self.fields.get(name)
        return found.value if found else ""


def analyse(result: ExtractionResult, organisation: Any = None) -> Proposal:
    proposal = Proposal(notes=list(result.notes))
    for name, candidate in result.fields.items():
        if name in FIELDS and candidate.value:
            proposal.fields[name] = candidate
    return proposal
