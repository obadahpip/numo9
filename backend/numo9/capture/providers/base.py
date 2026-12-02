"""The extraction provider interface (E-05-T04, ADR-0012).

A provider reads one document and answers a provider-neutral ``ExtractionResult``:

- ``pages`` — size of each page (points for PDFs, pixels for images; only the ratio matters);
- ``words`` — every word read, with its page and its box **normalised to the page** (0–1,
  top-left origin) and the engine's confidence in it (1.0 for a PDF text layer);
- ``source`` — ``text_layer``, ``ocr`` or ``provider``, and ``quality`` — how trustworthy the text
  is as a whole (mean OCR word confidence; 1.0 for a text layer);
- ``fields`` — values the provider already named itself (a paid reader's ``InvoiceTotal``…), each
  with the provider's confidence and region — optional: the Numo9 parsers (E-05-T06) read the
  words of every provider the same way;
- ``notes`` — codes of what the reading did (``rotated``, ``deskewed``…), never document text.

Errors are ``ExtractionError`` with a stable code; ``retry`` tells the pipeline whether trying
again can help (a timeout can; a password-protected PDF can't).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from statistics import median
from typing import Any, Protocol, runtime_checkable

TEXT_LAYER = "text_layer"
OCR = "ocr"
PROVIDER = "provider"


class ExtractionError(Exception):
    """A document that couldn't be read: ``code`` is stable (``capture.read.timeout``…)."""

    code = "capture.read.failed"
    retry = False

    def __init__(self, message: str = "", *, code: str | None = None, retry: bool | None = None):
        super().__init__(message or self.code)
        if code is not None:
            self.code = code
        if retry is not None:
            self.retry = retry


class ProviderTimeout(ExtractionError):
    code = "capture.read.timeout"
    retry = True


class ProviderUnavailable(ExtractionError):
    code = "capture.read.unavailable"
    retry = True


class PasswordProtected(ExtractionError):
    code = "capture.read.password"


class UnsupportedDocument(ExtractionError):
    code = "capture.read.unsupported"


@dataclass(frozen=True)
class Box:
    page: int
    x0: float
    y0: float
    x1: float
    y1: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "page": self.page,
            "x0": round(self.x0, 4),
            "y0": round(self.y0, 4),
            "x1": round(self.x1, 4),
            "y1": round(self.y1, 4),
        }

    @staticmethod
    def union(boxes: Iterable[Box]) -> Box | None:
        items = list(boxes)
        if not items:
            return None
        page = items[0].page
        same = [b for b in items if b.page == page]
        return Box(
            page,
            min(b.x0 for b in same),
            min(b.y0 for b in same),
            max(b.x1 for b in same),
            max(b.y1 for b in same),
        )


@dataclass(frozen=True)
class Word:
    text: str
    box: Box
    confidence: float = 1.0
    #: The engine's own line number (OCR: Tesseract's block / paragraph / line, in reading order
    #: of the straightened image); 0 = unknown — lines are then found from the boxes.
    line: int = 0


@dataclass(frozen=True)
class Page:
    number: int
    width: float
    height: float


@dataclass(frozen=True)
class Candidate:
    """A value a provider named itself (or a parser found): normalised value, confidence 0–1."""

    name: str
    value: str
    confidence: float
    box: Box | None = None
    raw_text: str = ""


@dataclass(frozen=True)
class Line:
    """Words on one printed line, left to right."""

    words: tuple[Word, ...]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def box(self) -> Box | None:
        return Box.union(w.box for w in self.words)

    @property
    def page(self) -> int:
        return self.words[0].box.page

    @property
    def confidence(self) -> float:
        return min((w.confidence for w in self.words), default=0.0)


@dataclass
class ExtractionResult:
    provider: str
    source: str
    quality: float
    pages: list[Page] = field(default_factory=list)
    words: list[Word] = field(default_factory=list)
    fields: dict[str, Candidate] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def lines(self) -> list[Line]:
        return group_lines(self.words)

    def as_json(self) -> dict[str, Any]:
        """The job's ``raw_result``: everything needed to re-parse without reading again."""
        return {
            "provider": self.provider,
            "source": self.source,
            "quality": round(self.quality, 4),
            "pages": [asdict(p) for p in self.pages],
            "words": [
                [
                    w.text,
                    w.box.page,
                    *(round(v, 4) for v in (w.box.x0, w.box.y0, w.box.x1, w.box.y1)),
                    round(w.confidence, 3),
                    w.line,
                ]
                for w in self.words
            ],
            "fields": {
                name: {
                    "value": c.value,
                    "confidence": round(c.confidence, 3),
                    "box": c.box.as_dict() if c.box else None,
                    "raw_text": c.raw_text,
                }
                for name, c in self.fields.items()
            },
            "notes": list(self.notes),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> ExtractionResult:
        words = [
            Word(
                str(w[0]),
                Box(int(w[1]), float(w[2]), float(w[3]), float(w[4]), float(w[5])),
                float(w[6]),
                int(w[7]) if len(w) > 7 else 0,
            )
            for w in data.get("words", [])
        ]
        fields = {}
        for name, raw in (data.get("fields") or {}).items():
            box = raw.get("box")
            fields[name] = Candidate(
                name,
                str(raw.get("value", "")),
                float(raw.get("confidence", 0)),
                Box(**box) if box else None,
                str(raw.get("raw_text", "")),
            )
        return cls(
            provider=str(data.get("provider", "")),
            source=str(data.get("source", "")),
            quality=float(data.get("quality", 0)),
            pages=[Page(**p) for p in data.get("pages", [])],
            words=words,
            fields=fields,
            notes=list(data.get("notes", [])),
        )


def group_lines(words: Iterable[Word]) -> list[Line]:
    """Words → printed lines. Words with an engine line number keep the engine's lines (in its
    reading order — right for rotated photos, whose boxes are on the unrotated page); the others,
    per page, join a line when their vertical centres are within half a word height of it; lines
    top to bottom, words left to right."""
    by_page: dict[int, list[Word]] = {}
    numbered: dict[int, list[Word]] = {}
    for word in words:
        if not word.text.strip():
            continue
        if word.line:
            numbered.setdefault(word.line, []).append(word)
        else:
            by_page.setdefault(word.box.page, []).append(word)
    lines: list[Line] = [Line(tuple(numbered[key])) for key in sorted(numbered)]
    for page in sorted(by_page):
        items = sorted(by_page[page], key=lambda w: ((w.box.y0 + w.box.y1) / 2, w.box.x0))
        height = median([w.box.y1 - w.box.y0 for w in items]) or 0.01
        current: list[Word] = []
        centre = 0.0
        for word in items:
            middle = (word.box.y0 + word.box.y1) / 2
            if current and abs(middle - centre) > height * 0.5:
                lines.append(Line(tuple(sorted(current, key=lambda w: w.box.x0))))
                current = []
            current.append(word)
            centre = sum((w.box.y0 + w.box.y1) / 2 for w in current) / len(current)
        if current:
            lines.append(Line(tuple(sorted(current, key=lambda w: w.box.x0))))
    return lines


@runtime_checkable
class ExtractionProvider(Protocol):
    """Reads one document (ADR-0012). ``region`` is where the bytes are processed:
    ``onserver`` for Numo9's own servers, else a region code (``eu``, ``ca``…)."""

    key: str

    @property
    def region(self) -> str: ...

    def extract(self, data: bytes, mime: str, *, name: str = "") -> ExtractionResult: ...
