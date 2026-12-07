"""O-03-T03 — DocumentRequestItem ↔ A-06 Document (through DocumentRequestUpload: uploaded_by,
version); the request's period / tax year copied onto the document.

Acceptance: an upload is tagged with the request's period. Also: a second file is version 2 and
the first is kept (replaced); the same document twice on an item changes nothing; a document of
another organisation is refused.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError

from numo9.files.services import store_received
from numo9.practice.docrequests import current_upload, link_document
from numo9.practice.models import DocumentRequest, DocumentRequestItem, DocumentRequestUpload
from numo9.tenancy.context import org_context, practice_context
from tests.files_helpers import CSV, PDF
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(s3: str) -> EngagementWorld:
    return EngagementWorld()


def _item(w: EngagementWorld, **request: Any) -> DocumentRequestItem:
    row = DocumentRequest(
        practice=w.firm, organisation=w.maple, number="REQ-0001", title="Year-end", **request
    )
    row.save()
    item = DocumentRequestItem(practice=w.firm, request=row, label="Bank statements")
    item.save()
    return item


def _stored(org: Any, name: str, data: bytes) -> Any:
    with org_context(org):
        return store_received(org, name, data, source="upload")


def test_upload_is_tagged_with_the_request_period(w: EngagementWorld) -> None:
    item = _item(w, period="2026-12", tax_year=2026)
    first = _stored(w.maple, "dec.pdf", PDF)
    upload, created = link_document(item, first, user=w.ana)
    assert created and upload.version == 1 and upload.uploaded_by == w.ana
    first.refresh_from_db()
    assert (first.period, first.tax_year) == ("2026-12", 2026)
    assert first.tags == ["document-request", "REQ-0001"]
    assert first.organisation_id == w.maple.pk and first.folder == "inbox"
    with practice_context(w.firm), org_context(w.maple):
        assert list(item.documents.all()) == [first]

    second = _stored(w.maple, "dec.csv", CSV)
    replacement, created = link_document(item, second, user=w.ana)
    assert created and replacement.version == 2
    upload.refresh_from_db()
    assert upload.replaced_at is not None  # history kept
    assert current_upload(item) == replacement
    assert DocumentRequestUpload._base_manager.filter(item=item).count() == 2

    again, created = link_document(item, second, user=w.ana)
    assert not created and again == replacement


def test_document_of_another_organisation_is_refused(w: EngagementWorld) -> None:
    item = _item(w)
    theirs = _stored(w.erable, "theirs.pdf", PDF)
    with pytest.raises(ValidationError) as caught:
        link_document(item, theirs, user=w.ana)
    assert caught.value.error_dict["document"][0].code == "practice.request.foreign_document"
    assert DocumentRequestUpload._base_manager.count() == 0


def test_no_period_keeps_the_document_untagged_by_period(w: EngagementWorld) -> None:
    item = _item(w)
    document = _stored(w.maple, "x.pdf", PDF)
    link_document(item, document)
    document.refresh_from_db()
    assert document.period == "" and document.tax_year is None
    assert "document-request" in document.tags
