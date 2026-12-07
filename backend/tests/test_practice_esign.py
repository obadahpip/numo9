"""O-02-T05 — ``ESignatureProvider`` + ``InHouseClickToSign``.

Acceptance: signing stores the evidence (signer, time, IP, browser, the PDF's SHA-256, consent
text, a certificate PDF with the client's documents); a hash mismatch on an altered PDF is
detected; a signed letter can't change.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.files.models import Document
from numo9.practice import catalogue
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.esign import InHouseClickToSign, consent_text, provider_for, sha256
from numo9.practice.letters import current_template
from numo9.practice.models import EngagementLetter, LetterStatus, SignedLetterImmutable
from numo9.tenancy.context import org_context
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.7 engagement letter v1 for Maple & Pine"


@pytest.fixture
def w(s3: str, monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    return EngagementWorld()


def _letter(w: EngagementWorld) -> EngagementLetter:
    engagement = create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)])
    letter = EngagementLetter(
        practice=w.firm,
        engagement=engagement,
        version=1,
        template=current_template(w.firm),
        text="Letter",
        sha256=sha256(PDF),
    )
    letter.save()
    return letter


def test_signing_stores_the_evidence_and_a_certificate(w: EngagementWorld) -> None:
    letter = _letter(w)
    provider: Any = provider_for(letter)
    assert isinstance(provider, InHouseClickToSign)
    evidence = provider.sign(letter, signer=w.ana, ip="203.0.113.7", user_agent="Firefox/132.0")
    letter.refresh_from_db()
    assert letter.status == LetterStatus.SIGNED
    assert (letter.signer, letter.signer_name, letter.signer_email) == (
        w.ana,
        "Ana Owner",
        "ana@mapleandpine.ca",
    )
    assert letter.signed_at is not None and letter.signer_ip == "203.0.113.7"
    assert letter.signer_user_agent == "Firefox/132.0"
    assert letter.consent_text == consent_text(letter) == evidence.consent
    assert "ENG-0001 (version 1)" in letter.consent_text
    assert evidence.sha256 == letter.sha256 == sha256(PDF)
    with org_context(w.maple):
        certificate = Document.objects.get(pk=letter.certificate_id)
    assert certificate.name == "ENG-0001-v1-signature.pdf"
    assert "ENG-0001" in certificate.tags and len(letter.certificate_sha256) == 64


def test_an_altered_pdf_fails_verification(w: EngagementWorld) -> None:
    letter = _letter(w)
    provider = InHouseClickToSign()
    assert provider.verify(letter, PDF)
    assert not provider.verify(letter, PDF + b" ")
    assert not provider.verify(letter, PDF.replace(b"v1", b"v2"))


def test_a_signed_letter_is_immutable(w: EngagementWorld) -> None:
    letter = _letter(w)
    InHouseClickToSign().sign(letter, signer=w.ana, ip=None, user_agent="")
    letter.text = "Changed after signing"
    with pytest.raises(SignedLetterImmutable):
        letter.save()
