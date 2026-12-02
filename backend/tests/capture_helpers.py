"""Shared helpers for the capture tests (E-05): documents of the inbox, capture jobs."""

from __future__ import annotations

import hashlib
from typing import Any

from numo9.files import storage
from numo9.files.models import Document, DocumentStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def document(
    org: Organisation,
    name: str = "receipt.pdf",
    data: bytes = b"",
    *,
    mime: str = "application/pdf",
    store: bool = False,
    status: str = DocumentStatus.CLEAN,
    **fields: Any,
) -> Document:
    """A document of the organisation's inbox (clean by default). ``store`` puts ``data`` in the
    files bucket (needs the ``s3`` fixture)."""
    with org_context(org):
        made = Document(
            organisation=org,
            name=name,
            file_key=storage.new_key(org, name),
            mime=mime,
            size=len(data),
            sha256=hashlib.sha256(data or name.encode()).hexdigest(),
            status=status,
            **fields,
        )
        made.save()
        if store:
            storage.put_bytes(made.file_key, data, mime)
    return made


def lines_of(*texts: str) -> list[Any]:
    """Printed lines (one per text, top to bottom) as the parsers see them."""
    from numo9.capture.providers.base import Box, Line, Word

    out = []
    for row, text in enumerate(texts):
        words = []
        x = 0.05
        for token in text.split():
            width = 0.012 * len(token)
            words.append(Word(token, Box(1, x, 0.02 + row * 0.03, x + width, 0.04 + row * 0.03)))
            x += width + 0.01
        out.append(Line(tuple(words)))
    return out


def result_of(*texts: str, quality: float = 1.0, source: str = "text_layer") -> Any:
    """An ExtractionResult whose words print ``texts``, one line each."""
    from numo9.capture.providers.base import ExtractionResult, Page

    words = [w for line in lines_of(*texts) for w in line.words]
    return ExtractionResult(
        provider="fixture", source=source, quality=quality, pages=[Page(1, 612, 792)], words=words
    )
