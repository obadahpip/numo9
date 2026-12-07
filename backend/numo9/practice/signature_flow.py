"""The engagement letter's signature flow (O-02-T07).

- ``send_for_signature(engagement, user)`` — issues a new letter version (``letters.issue_letter``:
  PDF, hash, stored with the client's documents; a pending earlier version is withdrawn) and, from
  ``proposed``, moves the engagement to ``awaiting_signature`` (``via="signature"``). Sending again
  while waiting re-issues: the old letter can no longer be signed. Only ``proposed`` /
  ``awaiting_signature`` engagements can be sent (``practice.signature.not_sendable``).
- ``pending_signatures(organisation)`` — the letters waiting for the organisation's signature: the
  portal's "What needs you" task (O-05 reads this seam).
- ``sign(letter, user, ip=…, user_agent=…, consent=True)`` — only the pending (current) letter
  (``practice.signature.not_pending``), only with the consent ticked
  (``practice.signature.consent``) and only by an **Owner** of the organisation
  (``practice.signature.not_owner``): the provider records the evidence and the certificate
  (``esign``), then the engagement moves to ``engaged``
  (``via="signature"``). The signed letter is locked; a new version needs a new signature.
- ``withdraw(engagement, user, reason)`` — takes the pending letter back; the engagement returns to
  ``proposed``.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.models import Organisation, OrganisationMember, OrganisationRole

from . import states
from .esign import provider_for
from .letters import issue_letter
from .models import Engagement, EngagementLetter, EngagementStatus, LetterStatus

S = EngagementStatus


def pending_signatures(organisation: Organisation) -> QuerySet[EngagementLetter]:
    return EngagementLetter._base_manager.filter(
        engagement__organisation=organisation,
        engagement__deleted_at__isnull=True,
        status=LetterStatus.SENT,
    ).select_related("engagement", "engagement__practice")


def current_letter(engagement: Engagement) -> EngagementLetter | None:
    found: EngagementLetter | None = (
        EngagementLetter._base_manager.filter(engagement=engagement).order_by("-version").first()
    )
    return found


@transaction.atomic
def send_for_signature(engagement: Engagement, *, user: Any = None) -> EngagementLetter:
    engagement.refresh_from_db()
    if engagement.status not in (S.PROPOSED, S.AWAITING_SIGNATURE):
        raise ValidationError(
            _("Only a proposed engagement, or one waiting for its signature, can be sent."),
            code="practice.signature.not_sendable",
        )
    letter: EngagementLetter = issue_letter(engagement, user=user)
    provider_for(letter).request(letter)
    letter.save(update_fields=["provider", "updated_at"])
    if engagement.status == S.PROPOSED:
        states.transition(
            engagement,
            S.AWAITING_SIGNATURE,
            user=user,
            via="signature",
            meta={"letter_version": letter.version},
        )
    return letter


def is_owner(user: Any, organisation: Organisation) -> bool:
    return OrganisationMember.objects.filter(
        organisation=organisation, user=user, role=OrganisationRole.OWNER
    ).exists()


@transaction.atomic
def sign(
    letter: EngagementLetter,
    *,
    user: Any,
    ip: str | None = None,
    user_agent: str = "",
    consent: bool = False,
) -> EngagementLetter:
    letter = EngagementLetter._base_manager.select_for_update().get(pk=letter.pk)
    engagement = letter.engagement
    if letter.status != LetterStatus.SENT or engagement.status != S.AWAITING_SIGNATURE:
        raise ValidationError(
            _("This letter isn't waiting for a signature any more: open the latest version."),
            code="practice.signature.not_pending",
        )
    if not is_owner(user, engagement.organisation):
        raise ValidationError(
            _("Only an owner of %(organisation)s can sign its engagement letter.")
            % {"organisation": engagement.organisation.name},
            code="practice.signature.not_owner",
        )
    if not consent:
        raise ValidationError(
            _("Tick the box to confirm you have read and agree to the letter."),
            code="practice.signature.consent",
        )
    provider_for(letter).sign(letter, signer=user, ip=ip, user_agent=user_agent)
    states.transition(
        engagement,
        S.ENGAGED,
        user=user,
        via="signature",
        reason=_("Engagement letter version %(version)d signed.") % {"version": letter.version},
        meta={"letter_version": letter.version, "sha256": letter.sha256},
    )
    return letter


@transaction.atomic
def withdraw(engagement: Engagement, *, user: Any = None, reason: str = "") -> None:
    letter = current_letter(engagement)
    if letter is None or letter.status != LetterStatus.SENT:
        raise ValidationError(
            _("There's no letter waiting for a signature."), code="practice.signature.not_pending"
        )
    letter.status = LetterStatus.WITHDRAWN
    letter.withdrawn_at = timezone.now()
    letter.save(update_fields=["status", "withdrawn_at", "updated_at"])
    states.transition(engagement, S.PROPOSED, user=user, via="signature", reason=reason)
