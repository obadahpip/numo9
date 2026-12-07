"""Engagement letter signatures in the portal (O-05-T12), on the O-02 flow and evidence
(``practice.signature_flow`` / ``practice.esign``, O-02-T05 / T07):

- ``letters(organisation, language)`` — the letters waiting for the organisation's signature and
  the ones it signed (newest first), each with the engagement (number, title, practice), the
  letter (version, text, PDF document, SHA-256 fingerprint), the **consent text** in the reader's
  language and, once signed, the **evidence summary** (signer, time, IP, browser, consent,
  certificate and its fingerprint);
- ``sign(letter, user, typed_name, consent, ip, user_agent)`` — the person types their full name
  (it must match the name on their account, spaces and case aside: an affirmation, not a
  password) and ticks the consent; then ``signature_flow.sign`` records the evidence and the
  certificate and moves the engagement to **engaged**; the typed name is kept in the audit event
  ``portal.letter.signed``. Only an Owner signs (O-02 rule).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.practice.engagements_api import present_letter
from numo9.practice.esign import consent_text
from numo9.practice.models import EngagementLetter, LetterStatus
from numo9.practice.signature_flow import is_owner
from numo9.practice.signature_flow import sign as flow_sign


def _plain(name: str) -> str:
    return " ".join((name or "").split()).casefold()


def row(letter: EngagementLetter, language: str) -> dict[str, Any]:
    engagement = letter.engagement
    return {
        **present_letter(letter),
        "engagement": {
            "id": str(engagement.public_id),
            "number": engagement.number,
            "title": engagement.title,
            "status": engagement.status,
            "practice": engagement.practice.name,
        },
        "consent": consent_text(letter, language)
        if letter.status == LetterStatus.SENT
        else letter.consent_text,
    }


def letters(organisation: Any, language: str) -> dict[str, Any]:
    rows = (
        EngagementLetter._base_manager.filter(
            engagement__organisation=organisation,
            engagement__deleted_at__isnull=True,
            status__in=(LetterStatus.SENT, LetterStatus.SIGNED),
        )
        .select_related("engagement", "engagement__practice", "document", "certificate")
        .order_by("-sent_at", "-pk")
    )
    found = [row(letter, language) for letter in rows]
    return {
        "pending": [r for r in found if r["status"] == LetterStatus.SENT],
        "signed": [r for r in found if r["status"] == LetterStatus.SIGNED],
    }


def find(organisation: Any, public_id: Any) -> EngagementLetter | None:
    found: EngagementLetter | None = (
        EngagementLetter._base_manager.filter(
            public_id=public_id, engagement__organisation=organisation
        )
        .select_related("engagement", "engagement__practice", "document", "certificate")
        .first()
    )
    return found


@transaction.atomic
def sign(
    letter: EngagementLetter,
    user: Any,
    *,
    typed_name: str,
    consent: bool,
    ip: str | None,
    user_agent: str,
) -> EngagementLetter:
    from numo9.audit.service import record

    organisation = letter.engagement.organisation
    if not is_owner(user, organisation):
        raise ValidationError(
            _("Only an owner of %(organisation)s can sign its engagement letter.")
            % {"organisation": organisation.name},
            code="practice.signature.not_owner",
        )
    expected = user.name or user.email
    if not _plain(typed_name) or _plain(typed_name) != _plain(expected):
        raise ValidationError(
            _("Type your full name as it appears on your account: %(name)s.") % {"name": expected},
            code="portal.signature.typed_name",
        )
    signed = flow_sign(letter, user=user, ip=ip, user_agent=user_agent, consent=consent)
    record(
        "portal.letter.signed",
        obj=signed,
        organisation=organisation,
        changes={"typed_name": [None, " ".join(typed_name.split())]},
        actor=user,
    )
    return signed
