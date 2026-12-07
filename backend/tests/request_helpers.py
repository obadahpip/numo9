"""Shared helpers for the document request tests (O-03)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.files.models import Document, DocumentStatus
from numo9.practice import docrequests
from numo9.practice.docrequests import ItemInput
from numo9.practice.models import DocumentRequest, DocumentRequestItem
from numo9.tenancy.context import org_context
from tests.practice_helpers import EngagementWorld

ITEMS = (
    ItemInput("T4 slips", "Feuillets T4", required=True),
    ItemInput("Bank statements", "Relevés bancaires", required=True),
    ItemInput("Asset invoices", "Factures d’actifs", required=False),
)


def draft(w: EngagementWorld, **fields: Any) -> DocumentRequest:
    values: dict[str, Any] = {
        "user": w.sam,
        "title": "Year-end 2026",
        "items": ITEMS,
        "tax_year": 2026,
        "period": "2026-12",
        "due_date": dt.date(2027, 2, 15),
        **fields,
    }
    return docrequests.create_request(w.firm, w.maple, **values)


def sent(w: EngagementWorld, **fields: Any) -> DocumentRequest:
    request = draft(w, **fields)
    docrequests.send(request, user=w.sam)
    request.refresh_from_db()
    return request


def items(request: DocumentRequest) -> list[DocumentRequestItem]:
    return docrequests.items_of(request)


def document(org: Any, name: str = "file.pdf", *, clean: bool = True, by: Any = None) -> Document:
    """A document row of ``org`` (no object in storage — enough for links and reviews)."""
    with org_context(org):
        row = Document(
            organisation=org,
            name=name,
            file_key=f"org/{org.public_id}/test/{name}",
            size=10,
            sha256=name.encode().hex()[:64],
            status=DocumentStatus.CLEAN if clean else DocumentStatus.SCANNING,
            created_by=by,
        )
        row.save()
        return row


def uploaded(w: EngagementWorld, item: DocumentRequestItem, name: str = "file.pdf") -> Any:
    """Ana sends a clean file for ``item``."""
    return docrequests.upload_received(item, document(w.maple, name, by=w.ana), user=w.ana)
