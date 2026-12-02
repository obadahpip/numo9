"""Checks before a document is read (E-05-T19).

The reader only ever sees files the A-06 inbox accepted, and checks them again itself:

- **status** — only *clean* documents (scanned by ClamAV, not quarantined, not removed) are read;
- **type from the content** — the bytes must be what the document's type says (libmagic, the A-06
  ``filetypes.detect`` rules) and a type a bill can be read from (PDF, PNG, JPEG, TIFF, HEIC);
  an executable renamed ``.pdf`` or a ZIP is refused ``capture.read.mime``, never parsed;
- **size** — at most the A-06 25 MB limit; images at most ``MAX_PIXELS`` (decompression bombs
  are refused, not decoded);
- password-protected PDFs are refused by the on-server engine (``capture.read.password``) with a
  message asking the sender for an unlocked copy; they are never retried or sent anywhere.

Every refusal is an ``ExtractionError`` (not retried): the item ends "Read failed — enter
manually" with the reason.
"""

from __future__ import annotations

from typing import Any

from PIL import Image

from numo9.files.filetypes import detect
from numo9.files.models import MAX_FILE_SIZE, DocumentStatus

from .providers.base import ExtractionError, UnsupportedDocument

READABLE = frozenset(
    {"application/pdf", "image/png", "image/jpeg", "image/tiff", "image/heic", "image/heif"}
)
#: 60 megapixels: a 300 dpi letter page is 8.4 MP; larger is a bomb or not a receipt.
MAX_PIXELS = 60_000_000

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class DocumentRefused(ExtractionError):
    code = "capture.read.refused"


def check_document(document: Any) -> None:
    if document.deleted_at is not None or document.status != DocumentStatus.CLEAN:
        raise DocumentRefused(code="capture.read.not_clean")
    if document.mime not in READABLE:
        raise UnsupportedDocument(code="capture.read.mime")
    if document.size > MAX_FILE_SIZE:
        raise DocumentRefused(code="capture.read.too_large")


def check_bytes(document: Any, data: bytes) -> None:
    if len(data) > MAX_FILE_SIZE:
        raise DocumentRefused(code="capture.read.too_large")
    found = detect(document.name, data)
    if not found.ok or found.stored_type != document.mime:
        raise UnsupportedDocument(code="capture.read.mime")
