"""W-01-T19 — attachments through the public API (files:write), through the A-06 documents
service: a PDF is stored, sniffed, hashed and queued for the virus scan, attached to an invoice;
the **25 MB limit is enforced** (413, nothing stored); a renamed executable is refused (415);
the same file twice links to the first document; the record must belong to the organisation."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.files.attachments import attachments_of
from numo9.files.models import MAX_FILE_SIZE, Document
from numo9.sales.models import Invoice
from numo9.tenancy.context import org_context
from tests.files_helpers import EXE, PDF
from tests.public_api_helpers import bearer, issue_key
from tests.sales_helpers import draft, sales_books

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

URL = "/api/public/v1/attachments"


@pytest.fixture
def ctx(sent: Any) -> dict[str, Any]:
    books = sales_books()
    invoice = draft(books, [("1", "100.00", "sales.ON.standard")])
    _key, plain = issue_key(books["org"], ["files:write"])
    return {**books, "invoice": invoice, "plain": plain}


def upload(ctx: dict[str, Any], name: str, data: bytes, **fields: str) -> Any:
    return Client().post(
        URL, {"file": SimpleUploadedFile(name, data), **fields}, headers=bearer(ctx["plain"])
    )


def stored(org: Any) -> int:
    with org_context(org):
        return Document.objects.filter(deleted_at__isnull=True).count()


def test_upload_and_attach_to_an_invoice(ctx: dict[str, Any]) -> None:
    invoice: Invoice = ctx["invoice"]
    response = upload(
        ctx, "receipt.pdf", PDF, record_type="invoice", record_id=str(invoice.public_id)
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert (body["name"], body["size"], body["status"], body["duplicate"]) == (
        "receipt.pdf",
        len(PDF),
        "scanning",
        False,
    )
    assert body["mime"] == "application/pdf" and len(body["sha256"]) == 64
    with org_context(ctx["org"]):
        links = list(attachments_of("sales.Invoice", invoice.public_id))
    assert [str(link.document.public_id) for link in links] == [body["document_id"]]
    again = upload(ctx, "copy.pdf", PDF)
    assert again.status_code == 201 and again.json()["duplicate"] is True
    assert again.json()["document_id"] == body["document_id"] and stored(ctx["org"]) == 1


def test_25_mb_limit_is_enforced(ctx: dict[str, Any]) -> None:
    too_big = PDF + b"0" * (MAX_FILE_SIZE + 1 - len(PDF))
    response = upload(ctx, "huge.pdf", too_big)
    assert response.status_code == 413, response.content
    assert response["Content-Type"] == "application/problem+json"
    assert response.json()["code"] == "files.too_large"
    assert stored(ctx["org"]) == 0


def test_wrong_type_unknown_record_and_scope(ctx: dict[str, Any]) -> None:
    renamed = upload(ctx, "invoice.pdf", EXE)
    assert renamed.status_code == 415, renamed.content
    assert stored(ctx["org"]) == 0
    missing = upload(
        ctx, "r.pdf", PDF, record_type="invoice", record_id="7d0c1c1e-0000-4000-8000-000000000000"
    )
    assert missing.status_code == 404 and stored(ctx["org"]) == 0
    half = upload(ctx, "r.pdf", PDF, record_type="invoice")
    assert half.status_code == 400
    _key, read_only = issue_key(ctx["org"], ["accounting:read"])
    response = Client().post(
        URL, {"file": SimpleUploadedFile("r.pdf", PDF)}, headers=bearer(read_only)
    )
    assert response.status_code == 403 and response.json()["code"] == "scope_missing"
