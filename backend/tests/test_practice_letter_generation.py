"""O-02-T06 — letter generation: PDF on the A-10 pipeline (Letter, inch margins), stored in the
client organisation's Documents (A-06) tagged with the engagement.

Acceptance: the PDF is stored; the preview equals the file (same text; the stored bytes are the
ones fingerprinted).
"""

from __future__ import annotations

import datetime as dt

import pytest

from numo9.files import storage
from numo9.files.models import Document
from numo9.practice import catalogue
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.esign import sha256
from numo9.practice.letters import issue_letter, preview_text
from numo9.tenancy.context import org_context
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(s3: str, monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    return EngagementWorld()


def test_issued_letter_is_stored_and_equals_the_preview(w: EngagementWorld) -> None:
    engagement = create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)])
    preview = preview_text(engagement)
    letter = issue_letter(engagement, user=w.sam)
    assert (letter.version, letter.language, letter.status) == (1, "en-ca", "sent")
    assert letter.text == preview
    with org_context(w.maple):
        document = Document.objects.get(pk=letter.document_id)
    assert document.name == "ENG-0001-letter-v1.pdf"
    assert {"ENG-0001", "engagement-letter"} <= set(document.tags)
    with storage.open_object(document.file_key) as stored:
        data = stored.read()
    assert data.startswith(b"%PDF") and sha256(data) == letter.sha256
    second = issue_letter(engagement, user=w.sam, language="fr-ca")
    assert second.version == 2 and "Lettre de mission ENG-0001" in second.text
    letter.refresh_from_db()
    assert letter.status == "withdrawn" and letter.withdrawn_at is not None
