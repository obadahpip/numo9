"""E-05-T19 — security: MIME validation, password-protected PDF rejection, no PII in logs.

Acceptance: the tests are green and the log scan is clean — a full capture (a receipt arriving,
read, listed, opened and confirmed into a draft bill) writes no supplier name, Business Number,
invoice number, amount, address or sender in any log line. Also: the reader checks the type from
the content again (an executable renamed .pdf, a ZIP, a CSV are never parsed), reads only clean
documents, refuses decompression bombs, and a password-protected PDF ends "Read failed" with its
message at once — never retried, never sent anywhere.
"""

from __future__ import annotations

import io
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from django.test import Client
from PIL import Image

from numo9.capture import pipeline, providers
from numo9.capture.models import JobStatus
from numo9.capture.providers.base import UnsupportedDocument
from numo9.capture.providers.fixture import FixtureProvider
from numo9.capture.providers.onserver import OnServerProvider
from numo9.files.models import DocumentStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.bill_helpers import DAY, bill_books
from tests.capture_helpers import document, read_item
from tests.files_helpers import CSV, EXE, plain_zip

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]
FIXTURES = Path(__file__).parent / "fixtures" / "capture"


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def fixture_provider(settings: Any) -> Iterator[FixtureProvider]:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    provider = providers.get("fixture")
    assert isinstance(provider, FixtureProvider)
    provider.reset()
    yield provider
    provider.reset()


def read(org: Organisation, name: str, data: bytes, **fields: Any) -> Any:
    item = document(org, name, data, store=True, **fields)
    with org_context(org):
        return pipeline.run(pipeline.job_for(item))


@pytest.mark.parametrize(
    ("name", "data", "mime"),
    [
        ("invoice.pdf", EXE, "application/pdf"),  # an executable renamed .pdf
        ("invoice.pdf", plain_zip(), "application/pdf"),
        ("photo.jpg", b"%PDF-1.4 not a photo", "image/jpeg"),  # content ≠ type
        ("bank.csv", CSV, "text/csv"),  # not a type a bill is read from
    ],
)
def test_the_type_is_checked_from_the_content(
    org: Organisation, fixture_provider: FixtureProvider, name: str, data: bytes, mime: str
) -> None:
    job = read(org, name, data, mime=mime)
    assert (job.status, job.error_code) == (JobStatus.FAILED, "capture.read.mime")
    assert fixture_provider.calls == []  # never handed to the reader
    assert job.attempts == 1


@pytest.mark.parametrize("status", [DocumentStatus.SCANNING, DocumentStatus.INFECTED])
def test_only_clean_documents_are_read(
    org: Organisation, fixture_provider: FixtureProvider, status: str
) -> None:
    job = read(org, "r.pdf", b"%PDF-1.4 receipt", status=status)
    assert (job.status, job.error_code) == (JobStatus.FAILED, "capture.read.not_clean")
    assert fixture_provider.calls == []


def test_a_password_protected_pdf_is_refused_at_once(org: Organisation, settings: Any) -> None:
    from pypdf import PdfReader, PdfWriter

    settings.NUMO9_CAPTURE_PROVIDER = "onserver"
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO((FIXTURES / "01-invoice-en.pdf").read_bytes())).pages:
        writer.add_page(page)
    writer.encrypt("secret")
    locked = io.BytesIO()
    writer.write(locked)
    job = read(org, "locked.pdf", locked.getvalue())
    assert (job.status, job.error_code, job.attempts) == (
        JobStatus.FAILED,
        "capture.read.password",
        1,
    )
    with org_context(org):
        assert job.raw_result == {} and job.fields.count() == 0
    from numo9.capture.api import error_message

    assert "locked with a password" in error_message(job.error_code)


def test_a_decompression_bomb_is_refused() -> None:
    bomb = io.BytesIO()
    Image.new("1", (9000, 9000), 1).save(bomb, "PNG")
    assert len(bomb.getvalue()) < 100_000  # tiny file, 81 megapixels
    with pytest.raises(UnsupportedDocument) as refused:
        OnServerProvider().extract(bomb.getvalue(), "image/png")
    assert refused.value.code == "capture.read.too_large"


PII = (
    "Cedar Supply Co.",
    "123456782",
    "INV-48213",
    "113.00",
    "100.00",
    "13.00",
    "77 Lakeshore Rd",
    "billing@cedar-supply.ca",
)


def test_no_pii_in_the_logs_of_a_full_capture(
    fixture_provider: FixtureProvider, caplog: pytest.LogCaptureFixture
) -> None:
    books = bill_books()
    org = books["org"]
    caplog.set_level(logging.DEBUG)
    job = read_item(
        org,
        "Cedar Supply Co.",
        "77 Lakeshore Rd, Toronto ON",
        "GST/HST No: 123456782 RT0001",
        "Invoice # INV-48213",
        f"Date {DAY.isoformat()}",
        "Subtotal $100.00",
        "HST 13% $13.00",
        "TOTAL $113.00",
    )
    with org_context(org):
        job.document.sender = "billing@cedar-supply.ca"
        job.document.save(update_fields=["sender"])
        fields = {f.name: f.value for f in job.fields.all()}
    client = Client()
    client.force_login(books["owner"])
    base = f"/api/v1/o/{org.public_id}/capture/items"
    assert client.get(base).status_code == 200
    assert client.get(f"{base}/{job.public_id}").status_code == 200
    confirmed = client.post(
        f"{base}/{job.public_id}/confirm",
        {
            "kind": "bill",
            "supplier": str(books["supplier"].public_id),
            "invoice_number": fields["invoice_number"],
            "date": DAY.isoformat(),
            "subtotal": "100.00",
            "hst": "13.00",
            "total": "113.00",
            "tax_code": fields["tax_code"],
        },
        content_type="application/json",
    )
    assert confirmed.status_code == 201, confirmed.json()
    assert caplog.records, "the capture wrote no log at all: the scan proved nothing"
    logged = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "capture.read.done" in logged and "capture.item.confirmed" in logged
    for secret in PII:
        assert secret not in logged, secret
