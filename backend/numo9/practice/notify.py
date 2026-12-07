"""Engagement notifications (O-02-T16) — A-07 email templates, English / French keys.

A ``states.TRANSITION_HOOK``:

- into ``awaiting_signature`` → every **Owner** of the organisation gets ``engagement_signature``
  (the letter to read and sign in the portal), in their own language;
- into ``engaged`` → the engagement's owner (a practice member; else the staff assigned to the
  organisation, else the practice admins) gets ``engagement_engaged``, in their language.

Messages go through ``queue_email`` (logged, sent by the worker after commit; kind
``practice.engagement.signature`` / ``.engaged``) from Numo9's address — the practice has no
sending domain of its own.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings

from numo9.tenancy.models import (
    OrganisationMember,
    OrganisationRole,
    PracticeAssignment,
    PracticeMember,
    PracticeRole,
)

from .models import Engagement, EngagementStatus, EngagementTransition


def _language(user: Any) -> str:
    return "fr-ca" if str(getattr(user, "locale", "")).lower().startswith("fr") else "en-ca"


def _first_name(user: Any) -> str:
    return str(user.name or user.email).split(" ")[0]


def _base_url() -> str:
    return str(getattr(settings, "FRONTEND_URL", "") or "").rstrip("/")


def _send(template: str, user: Any, context: dict[str, Any], kind: str) -> None:
    from numo9.notifications.mail import queue_email
    from numo9.notifications.templating import render_email

    language = _language(user)
    email = render_email(template, {**context, "first_name": _first_name(user)}, language=language)
    queue_email(
        user.email,
        email.subject,
        email.text,
        html=email.html,
        recipient=user,
        kind=kind,
        language=language,
    )


def _staff_to_tell(engagement: Engagement) -> list[Any]:
    if engagement.owner_staff is not None:
        return [engagement.owner_staff.user]
    assignment = PracticeAssignment.objects.filter(
        practice_id=engagement.practice_id, organisation=engagement.organisation, active=True
    ).first()
    staff = list(assignment.assigned_staff.all()) if assignment else []
    if not staff:
        staff = list(
            PracticeMember.objects.filter(
                practice_id=engagement.practice_id, role=PracticeRole.PRACTICE_ADMIN
            )
        )
    return [member.user for member in staff if member.suspended_at is None]


def on_transition(engagement: Engagement, transition: EngagementTransition) -> None:
    context = {
        "practice": engagement.practice.name,
        "organisation": engagement.organisation.name,
        "number": engagement.number,
        "title": engagement.title,
        "version": transition.meta.get("letter_version", ""),
    }
    if transition.to_status == EngagementStatus.AWAITING_SIGNATURE:
        link = f"{_base_url()}/o/{engagement.organisation.public_id}/home"
        owners = OrganisationMember.objects.filter(
            organisation=engagement.organisation, role=OrganisationRole.OWNER
        ).select_related("user")
        from numo9.notifications.services import event_allows

        for member in owners:
            # The owner may have turned these emails off in the portal (O-05-T17).
            if not event_allows(
                member.user, "practice.engagement.signature", "email", engagement.organisation
            ):
                continue
            _send(
                "engagement_signature",
                member.user,
                {**context, "link": link},
                "practice.engagement.signature",
            )
    elif transition.to_status == EngagementStatus.ENGAGED:
        link = f"{_base_url()}/p/{engagement.practice.public_id}/engagements/{engagement.public_id}"
        signed_by = transition.actor_label.split(" <")[0] if transition.via == "signature" else ""
        for user in _staff_to_tell(engagement):
            _send(
                "engagement_engaged",
                user,
                {**context, "link": link, "signed_by": signed_by},
                "practice.engagement.engaged",
            )
