"""Portal messages (O-05-T10): threads between an organisation and the practice that serves it.

**Who sees a thread** (``may_read``): the organisation's portal members (``access.member_access``)
and the staff of the thread's practice who may work on the organisation (O-02
``served_organisations``: assigned staff, practice admins, an active assignment); nobody else —
not another practice, not another organisation (RLS on the three tables), not practice staff once
the assignment ends.

- ``start_thread(organisation, user, subject, body, practice=None, attachments=())`` — a new
  thread with its first message; the practice is the one named (it must serve the organisation)
  or, from the organisation's side, the single practice that serves it (none: a thread of the
  organisation's own people);
- ``post(thread, user, body, attachments=())`` — a message: the body is sanitised to plain text
  (``models.sanitise_body``) and may not be empty; attachments are A-06 documents **of the same
  organisation** that are not infected; the author joins the participants, the thread's
  ``last_message_at`` moves, the author's read marker too; audited (``portal.message.posted``);
  the other participants are told (A-07 event ``portal.message``) — on the first message of a
  thread with a practice the assigned staff are told, on a practice reply the owners;
- ``unread(thread, user)`` / ``mark_read(thread, user)`` — messages of others since the person's
  read marker.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context
from numo9.tenancy.models import (
    Organisation,
    OrganisationMember,
    OrganisationRole,
    Practice,
    PracticeAssignment,
    PracticeMember,
)

from .access import member_access
from .models import PortalMessage, PortalThread, PortalThreadRead, sanitise_body

EVENT = "portal.message"


def _refuse(field: str, message: str, code: str) -> ValidationError:
    return ValidationError({field: ValidationError(message, code=code)})


def serves(practice: Practice, organisation: Organisation) -> bool:
    return PracticeAssignment.objects.filter(
        practice=practice, organisation=organisation, active=True
    ).exists()


def practice_side(user: Any, thread: PortalThread) -> bool:
    """``user`` reads the thread as staff of its practice (module docstring)."""
    from numo9.practice.engagements import may_work_on

    if thread.practice_id is None or not getattr(user, "is_authenticated", False):
        return False
    practice = thread.practice
    assert practice is not None  # noqa: S101 - practice_id checked above
    member = PracticeMember.objects.filter(
        practice=practice, user=user, suspended_at__isnull=True
    ).exists()
    return member and may_work_on(practice, user, thread.organisation)


def may_read(user: Any, thread: PortalThread) -> bool:
    return member_access(user, thread.organisation) is not None or practice_side(user, thread)


def default_practice(organisation: Organisation) -> Practice | None:
    serving = list(
        Practice.objects.filter(
            assignments__organisation=organisation, assignments__active=True
        ).distinct()[:2]
    )
    return serving[0] if len(serving) == 1 else None


def _documents(organisation: Organisation, ids: Sequence[Any]) -> list[Any]:
    from numo9.files.models import Document, DocumentStatus

    if not ids:
        return []
    with org_context(organisation):
        found = list(Document.objects.filter(public_id__in=list(ids), deleted_at__isnull=True))
    if len(found) != len(set(map(str, ids))) or any(
        d.status == DocumentStatus.INFECTED for d in found
    ):
        raise _refuse(
            "attachments",
            _("Attach files of this organisation that passed the virus check."),
            "portal.message.attachment",
        )
    return found


def _recipients(thread: PortalThread, author: Any, *, first: bool) -> list[Any]:
    people = {u.pk: u for u in thread.participants.all()}
    if thread.practice_id is not None:
        if practice_side(author, thread):
            owners = OrganisationMember.objects.filter(
                organisation=thread.organisation,
                role=OrganisationRole.OWNER,
                portal_access=True,
            ).select_related("user")
            for member in owners:
                people.setdefault(member.user.pk, member.user)
        elif first or not any(practice_side(u, thread) for u in people.values()):
            assignment = (
                PracticeAssignment.objects.filter(
                    practice_id=thread.practice_id, organisation=thread.organisation, active=True
                )
                .prefetch_related("assigned_staff__user")
                .first()
            )
            for staff in assignment.assigned_staff.all() if assignment else []:
                people.setdefault(staff.user.pk, staff.user)
    people.pop(author.pk, None)
    return [p for p in people.values() if p.is_active]


def _notify(thread: PortalThread, message: PortalMessage, author: Any, *, first: bool) -> None:
    from numo9.notifications.services import notify

    recipients = _recipients(thread, author, first=first)
    if not recipients:
        return
    excerpt = message.body if len(message.body) <= 140 else message.body[:139] + "…"
    notify(
        EVENT,
        recipients,
        params={"subject": thread.subject, "person": author.name, "excerpt": excerpt},
        link=f"/portal/{thread.organisation.public_id}/messages/{thread.public_id}",
        organisation=thread.organisation,
    )


def mark_read(thread: PortalThread, user: Any, at: Any = None) -> None:
    with org_context(thread.organisation):
        PortalThreadRead.objects.update_or_create(
            thread=thread,
            user=user,
            defaults={"organisation": thread.organisation, "read_at": at or timezone.now()},
        )


def unread(thread: PortalThread, user: Any) -> int:
    with org_context(thread.organisation):
        marker = PortalThreadRead.objects.filter(thread=thread, user=user).first()
        rows = PortalMessage.objects.filter(thread=thread, deleted_at__isnull=True).exclude(
            author=user
        )
        if marker is not None:
            rows = rows.filter(created_at__gt=marker.read_at)
        return rows.count()


@transaction.atomic
def post(
    thread: PortalThread, user: Any, body: str, attachments: Iterable[Any] = ()
) -> PortalMessage:
    from numo9.audit.service import record

    if not may_read(user, thread):
        raise _refuse("thread", _("You can't write in this thread."), "portal.message.thread")
    text = sanitise_body(body)
    if not text:
        raise _refuse("body", _("Write a message."), "portal.message.empty")
    files = _documents(thread.organisation, list(attachments))
    organisation = thread.organisation
    with org_context(organisation):
        first = not PortalMessage.objects.filter(thread=thread).exists()
        message = PortalMessage(organisation=organisation, thread=thread, author=user, body=text)
        message.created_by = user
        message.save()
        if files:
            message.attachments.set(files)
        thread.participants.add(user)
        thread.last_message_at = message.created_at
        thread.save(update_fields=["last_message_at", "updated_at"])
        mark_read(thread, user, message.created_at)
        record(
            "portal.message.posted",
            obj=thread,
            organisation=organisation,
            changes={"attachments": [None, len(files)]},
            actor=user,
        )
    transaction.on_commit(lambda: _notify(thread, message, user, first=first))
    return message


@transaction.atomic
def start_thread(
    organisation: Organisation,
    user: Any,
    subject: str,
    body: str,
    *,
    practice: Practice | None = None,
    attachments: Iterable[Any] = (),
) -> PortalThread:
    title = sanitise_body(subject)[:200]
    if not title:
        raise _refuse("subject", _("Give the conversation a subject."), "portal.thread.subject")
    if practice is None:
        practice = default_practice(organisation)
    elif not serves(practice, organisation):
        raise _refuse(
            "practice",
            _("That practice doesn't serve this organisation."),
            "portal.thread.practice",
        )
    with org_context(organisation):
        thread = PortalThread(
            organisation=organisation, practice=practice, subject=title, created_by=user
        )
        thread.save()
        thread.participants.add(user)
    if not may_read(user, thread):
        raise _refuse("thread", _("You can't write in this thread."), "portal.message.thread")
    post(thread, user, body, attachments)
    return thread


def register() -> None:
    from django.utils.translation import gettext_lazy

    from numo9.notifications.events import get_event, register_event
    from numo9.notifications.models import NotificationCategory
    from numo9.notifications.texts import is_registered, register_text

    if not is_registered("notifications.portal.message"):
        register_text(
            "notifications.portal.message",
            gettext_lazy("%(person)s: %(subject)s"),
            gettext_lazy("%(excerpt)s"),
        )
    try:
        get_event(EVENT)
    except LookupError:
        register_event(EVENT, NotificationCategory.SYSTEM, title_key="notifications.portal.message")
