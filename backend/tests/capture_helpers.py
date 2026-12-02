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
