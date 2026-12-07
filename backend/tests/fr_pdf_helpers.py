"""Helpers of the French document tests (X-02-T27…T39): text of a PDF, the approved French
fixtures in tests/snapshots/fr/ (draft wording until the client's reviewer signs off,
X-02-T48), and the "no English label left" check."""

from __future__ import annotations

import io
import os
import re
from collections.abc import Iterable
from pathlib import Path

import pdfplumber

NBSP = " "
SNAPSHOTS = Path(__file__).parent / "snapshots" / "fr"


def pdf_text(pdf: bytes) -> str:
    """Every page's text, spaces normalised (NBSP kept as a plain space for matching)."""
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        text = "\n".join(page.extract_text() or "" for page in document.pages)
    text = text.replace(NBSP, " ").replace(" ", " ")
    return "\n".join(
        line.rstrip() for line in re.sub(r"[ \t]+", " ", text).splitlines() if line.strip()
    )


def squeezed(text: str) -> str:
    return re.sub(r"\s+", "", text)


def assert_french(text: str, labels: Iterable[str], english: Iterable[str] = ()) -> None:
    flat = squeezed(text).casefold()  # table headers print in capitals (text-transform)
    missing = [label for label in labels if squeezed(label).casefold() not in flat]
    assert not missing, f"French labels missing: {missing}\n{text}"
    left = [word for word in english if word in text]
    assert not left, f"English left in the French document: {left}\n{text}"


def matches_fixture(name: str, text: str) -> None:
    path = SNAPSHOTS / name
    if os.environ.get("NUMO9_UPDATE_SNAPSHOTS") or not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    assert squeezed(text) == squeezed(path.read_text(encoding="utf-8"))
