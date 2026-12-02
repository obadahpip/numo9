"""The fixture provider (E-05-T04): reads nothing, answers what a test prepared — the full capture
flow runs in CI with no OCR engine and no network.

A document is answered, in order, by:

1. ``prepare(data, result)`` — a result registered for exactly these bytes (by SHA-256);
2. the document itself when it is a JSON description (``{"words": [[text, page, x0, y0, x1, y1,
   confidence]…], "fields": {name: {value, confidence, box}}, "quality": 0.9}`` — the raw-result
   format), after an optional ``%PDF-1.4`` first line (so the file passes the PDF type check);
3. otherwise an empty result (nothing found: every field Low).

``fail(data, error)`` makes the provider raise ``error`` for those bytes (a timeout, a password).
"""

from __future__ import annotations

import hashlib
import json

from .base import PROVIDER, ExtractionError, ExtractionResult


def _key(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FixtureProvider:
    key = "fixture"
    region = "onserver"

    def __init__(self) -> None:
        self.prepared: dict[str, ExtractionResult] = {}
        self.failures: dict[str, ExtractionError] = {}
        self.calls: list[str] = []

    def prepare(self, data: bytes, result: ExtractionResult) -> None:
        self.prepared[_key(data)] = result

    def fail(self, data: bytes, error: ExtractionError) -> None:
        self.failures[_key(data)] = error

    def reset(self) -> None:
        self.prepared.clear()
        self.failures.clear()
        self.calls.clear()

    def extract(self, data: bytes, mime: str, *, name: str = "") -> ExtractionResult:
        key = _key(data)
        self.calls.append(key)
        if key in self.failures:
            raise self.failures[key]
        if key in self.prepared:
            return self.prepared[key]
        text = data[9:] if data.startswith(b"%PDF-1.4\n") else data
        try:
            described = json.loads(text.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            described = None
        if isinstance(described, dict) and ("words" in described or "fields" in described):
            described.setdefault("provider", self.key)
            described.setdefault("source", PROVIDER)
            described.setdefault("quality", 1.0)
            return ExtractionResult.from_json(described)
        return ExtractionResult(provider=self.key, source=PROVIDER, quality=0.0)
