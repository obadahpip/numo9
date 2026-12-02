"""Field accuracy of the extraction over a labelled fixture set (E-05-T18).

``measure(folder, provider)`` reads every document listed in ``<folder>/labels.json`` with the
provider (the on-server engine by default), runs the same analysis as a capture item (parsers and
confidence scoring; no organisation, so no supplier matching or tax mapping — those depend on the
organisation's records and are tested apart), and compares each labelled field with the value
proposed:

- **field accuracy** = fields proposed exactly right ÷ fields labelled (a field not found counts
  as wrong);
- values are compared normalised: amounts to the cent, dates ISO, text without case, accents,
  spaces and punctuation (``HYDRO - QUEBEC`` = ``Hydro-Québec``);
- also per field, per kind of document (text PDF, scan, photo, poor photo) and per language, and
  the **confidence check**: how many wrong fields were *not* shown High (a wrong value shown High
  is the dangerous case).

``report_markdown(result)`` writes the report committed in docs/reference/capture-accuracy.md.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .analysis import analyse
from .models import band
from .providers.base import ExtractionProvider

MEASURED: tuple[str, ...] = (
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
MIMES = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}


def normalise(value: str) -> str:
    text = str(value or "").strip()
    try:
        return f"{Decimal(text):.2f}"
    except (InvalidOperation, ValueError):
        pass
    folded = unicodedata.normalize("NFKD", text.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in folded if not unicodedata.combining(c)))


@dataclass
class Tally:
    right: int = 0
    total: int = 0

    def add(self, ok: bool) -> None:
        self.total += 1
        self.right += int(ok)

    @property
    def rate(self) -> float:
        return self.right / self.total if self.total else 0.0


@dataclass
class Result:
    documents: int = 0
    overall: Tally = field(default_factory=Tally)
    by_field: dict[str, Tally] = field(default_factory=dict)
    by_kind: dict[str, Tally] = field(default_factory=dict)
    by_language: dict[str, Tally] = field(default_factory=dict)
    #: (right?, band) → count.
    bands: Counter[tuple[bool, str]] = field(default_factory=Counter)
    misses: list[tuple[str, str, str, str]] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def wrong_flagged(self) -> float:
        """Share of the wrong fields that were not shown High."""
        wrong = sum(n for (ok, _b), n in self.bands.items() if not ok)
        flagged = sum(n for (ok, b), n in self.bands.items() if not ok and b != "high")
        return flagged / wrong if wrong else 1.0

    def as_json(self) -> dict[str, Any]:
        def tallies(group: dict[str, Tally]) -> dict[str, Any]:
            return {k: {"right": t.right, "total": t.total} for k, t in sorted(group.items())}

        return {
            "documents": self.documents,
            "fields": {"right": self.overall.right, "total": self.overall.total},
            "accuracy": round(self.overall.rate, 4),
            "by_field": tallies(self.by_field),
            "by_kind": tallies(self.by_kind),
            "by_language": tallies(self.by_language),
            "wrong_not_high": round(self.wrong_flagged, 4),
            "bands": {f"{'right' if ok else 'wrong'}:{b}": n for (ok, b), n in self.bands.items()},
        }


def measure(folder: Path, provider: ExtractionProvider) -> Result:
    labels: dict[str, dict[str, Any]] = json.loads(
        (folder / "labels.json").read_text(encoding="utf-8")
    )
    result = Result()
    started = time.monotonic()
    for name, label in sorted(labels.items()):
        mime = MIMES[name.rsplit(".", 1)[-1].lower()]
        proposal = analyse(provider.extract((folder / name).read_bytes(), mime, name=name))
        result.documents += 1
        for key in MEASURED:
            if key not in label:
                continue
            candidate = proposal.fields.get(key)
            got = candidate.value if candidate else ""
            ok = normalise(got) == normalise(str(label[key]))
            for group, value in (
                (result.by_field, key),
                (result.by_kind, str(label.get("kind", ""))),
                (result.by_language, str(label.get("language", ""))),
            ):
                group.setdefault(value, Tally()).add(ok)
            result.overall.add(ok)
            result.bands[(ok, band(candidate.confidence if candidate else None))] += 1
            if not ok:
                result.misses.append((name, key, got, str(label[key])))
    result.seconds = time.monotonic() - started
    return result


def _pct(tally: Tally) -> str:
    return f"{tally.rate * 100:.1f} % ({tally.right}/{tally.total})"


def report_markdown(result: Result, *, provider: str, date: str) -> str:
    lines = [
        "# Capture field accuracy (E-05-T18)",
        "",
        "<!-- Generated by `python manage.py capture_accuracy --markdown …`. Do not edit. -->",
        "",
        f"Measured on {date} with the `{provider}` provider over the labelled synthetic fixture "
        f"set `backend/tests/fixtures/capture/` ({result.documents} documents, English and "
        "French; generated by `backend/tools/capture_fixtures.py`). Every labelled field counts: "
        "a field not found is wrong. Supplier matching and tax mapping need an organisation's "
        "records and are tested separately (`tests/test_capture_suppliers.py`, "
        "`tests/test_capture_taxmap.py`).",
        "",
        f"**Field accuracy: {_pct(result.overall)}** — target ≥ 80 %.",
        "",
        f"Wrong fields not shown as High: {result.wrong_flagged * 100:.1f} % — a wrong value is "
        "sent to the person first by its Low or Medium dot.",
        "",
        '!!! note "Synthetic documents"',
        "    The set is generated: clean fonts and layouts, so text PDFs and scans read almost",
        "    perfectly. The *hard* group (poor photos: small, skewed 6°–9°, noise, blur, low",
        "    JPEG quality) is the closest to real phone pictures; real receipts will score lower.",
        "    Re-measure on anonymised real receipts before relying on these numbers.",
        "",
        "## By field",
        "",
        "| Field | Accuracy |",
        "|---|---|",
        *[f"| `{k}` | {_pct(t)} |" for k, t in sorted(result.by_field.items())],
        "",
        "## By kind of document",
        "",
        "| Kind | Accuracy |",
        "|---|---|",
        *[f"| {k} | {_pct(t)} |" for k, t in sorted(result.by_kind.items())],
        "",
        "## By language",
        "",
        "| Language | Accuracy |",
        "|---|---|",
        *[f"| {k} | {_pct(t)} |" for k, t in sorted(result.by_language.items())],
        "",
        "## Confidence of right and wrong fields",
        "",
        "| | High | Medium | Low |",
        "|---|---|---|---|",
        *[
            f"| {'Right' if ok else 'Wrong'} | "
            + " | ".join(str(result.bands.get((ok, b), 0)) for b in ("high", "medium", "low"))
            + " |"
            for ok in (True, False)
        ],
        "",
        "## Fields read wrong",
        "",
        "| Document | Field | Read | Expected |",
        "|---|---|---|---|",
        *[f"| {n} | `{k}` | {got or '—'} | {want} |" for n, k, got, want in result.misses],
        "",
    ]
    return "\n".join(lines)
