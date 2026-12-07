"""E-signature of engagement letters (O-02-T05; ADR note in docs, O-02-T19).

``ESignatureProvider`` is the interface a signature service implements; Numo9 ships
``InHouseClickToSign``: the organisation's Owner ticks the consent and clicks Sign in the portal,
and Numo9 keeps the evidence on the letter —

- signer (user, name and email as they were), time, IP address, browser (user agent);
- the SHA-256 of the exact PDF that was sent (computed when the letter was issued, O-02-T06) —
  ``verify(letter, pdf)`` recomputes it, so an altered PDF is detected;
- the consent text shown, in the signer's language;
- a certificate PDF with all of it (A-10 pipeline), stored with the client's documents (A-06),
  and its own SHA-256.

A paid provider (DocuSign-like) can be plugged in later behind ``PROVIDERS`` without changing the
flow (``signature_flow.py``); its fee would be the client's (Quotation §6).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Protocol

from django.utils import timezone, translation
from django.utils.translation import gettext as _

from .models import EngagementLetter, LetterStatus


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def consent_text(letter: EngagementLetter, language: str | None = None) -> str:
    with translation.override(language or letter.language):
        return _(
            "I have read the engagement letter %(number)s (version %(version)d) and agree to its "
            "terms on behalf of %(organisation)s."
        ) % {
            "number": letter.engagement.number,
            "version": letter.version,
            "organisation": letter.engagement.organisation.name,
        }


@dataclass(frozen=True)
class SignatureEvidence:
    signer_id: int
    signed_at: Any
    ip: str | None
    user_agent: str
    sha256: str
    consent: str


class ESignatureProvider(Protocol):
    key: str

    def request(self, letter: EngagementLetter) -> None:
        """Ask for the signature (in-house: the portal task exists once the letter is sent)."""

    def sign(
        self, letter: EngagementLetter, *, signer: Any, ip: str | None, user_agent: str
    ) -> SignatureEvidence:
        """Record the signature and its evidence on the letter."""

    def verify(self, letter: EngagementLetter, pdf: bytes) -> bool:
        """Whether ``pdf`` is the letter that was signed."""


class InHouseClickToSign:
    key = "in_house"

    def request(self, letter: EngagementLetter) -> None:
        letter.provider = self.key

    def sign(
        self, letter: EngagementLetter, *, signer: Any, ip: str | None, user_agent: str
    ) -> SignatureEvidence:
        now = timezone.now()
        evidence = SignatureEvidence(
            signer_id=signer.pk,
            signed_at=now,
            ip=ip or None,
            user_agent=(user_agent or "")[:500],
            sha256=letter.sha256,
            consent=consent_text(letter),
        )
        certificate = self.certificate_pdf(letter, signer, evidence)
        stored = _store(
            letter, f"{letter.engagement.number}-v{letter.version}-signature.pdf", certificate
        )
        letter.signer = signer
        letter.signer_name = signer.name or signer.email
        letter.signer_email = signer.email
        letter.signed_at = now
        letter.signer_ip = evidence.ip
        letter.signer_user_agent = evidence.user_agent
        letter.consent_text = evidence.consent
        letter.certificate = stored
        letter.certificate_sha256 = sha256(certificate)
        letter.status = LetterStatus.SIGNED
        letter.save()
        return evidence

    def verify(self, letter: EngagementLetter, pdf: bytes) -> bool:
        return bool(letter.sha256) and sha256(pdf) == letter.sha256

    def certificate_pdf(
        self, letter: EngagementLetter, signer: Any, evidence: SignatureEvidence
    ) -> bytes:
        from numo9.documents.pdf import render_pdf

        engagement = letter.engagement
        return render_pdf(
            "practice/signature_certificate.html",
            {
                "practice": engagement.practice.name,
                "organisation": engagement.organisation.name,
                "number": engagement.number,
                "version": letter.version,
                "signer_name": signer.name or signer.email,
                "signer_email": signer.email,
                "signed_at": timezone.localtime(evidence.signed_at).isoformat(timespec="seconds"),
                "ip": evidence.ip or "—",
                "user_agent": evidence.user_agent or "—",
                "sha256": evidence.sha256,
                "consent": evidence.consent,
            },
            locale=letter.language,
        )


def _store(letter: EngagementLetter, name: str, data: bytes) -> Any:
    """A PDF stored with the client organisation's documents (A-06), tagged with the engagement."""
    from numo9.files.models import DocumentSource
    from numo9.files.services import store_received
    from numo9.tenancy.context import org_context

    organisation = letter.engagement.organisation
    with org_context(organisation):
        document = store_received(organisation, name, data, source=DocumentSource.UPLOAD)
        document.tags = [letter.engagement.number, "engagement-letter"]
        document.save(update_fields=["tags", "updated_at"])
    return document


PROVIDERS: dict[str, ESignatureProvider] = {"in_house": InHouseClickToSign()}


def provider_for(letter: EngagementLetter) -> ESignatureProvider:
    return PROVIDERS.get(letter.provider) or PROVIDERS["in_house"]
