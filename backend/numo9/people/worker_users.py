"""The worker ↔ user link of employee self-service (M-06-T02, models in ``selfservice_models``).

Reads:

- ``user_of(worker)`` — the active user linked to the worker (None: not linked, invited only, the
  user deactivated, or the link removed). Leave routing (``numo9.leave.routing.user_for_worker``),
  the timesheet import (``numo9.payroll.timesheet_import.user_of``), policy notifications and
  acknowledgements (M-05) all go through it — no more email matching;
- ``link_of(user, organisation=None)`` / ``worker_of(user, organisation=None)`` — the live link /
  worker of a user in the organisation (the current one by default);
- ``assert_own(worker, user)`` — refuses a self-service action by anyone but the linked user
  (the direct-deposit self-submission, M-04-T07, calls it);
- ``settings_for(organisation)`` — the organisation's ``SelfServiceSettings`` (defaults created
  on first read).

Changes (audited — ``WorkerUser`` is an ``AuditedModel`` and each change also records
``people.self_service.linked`` / ``.invited`` / ``.unlinked`` on the worker):

- ``link(worker, user, *, by=None, invitation=None)`` — links a member of the organisation (the
  user must have access to it: ``people.self_service.not_member``); refused when the worker is
  already linked to someone else (``people.self_service.worker_linked``) or the user to another
  worker of the organisation (``people.self_service.user_linked``); an invited row of the worker
  becomes the link;
- ``invite(worker, *, by, email=None)`` — "Invite to self-service" (M-06-T11): an A-02
  organisation-user invitation with the Employee role to the worker's email (or ``email``),
  recorded as the worker's invited row (a pending one is replaced); accepting it links the user
  (``on_invitation_accepted``, receiver of ``numo9.tenancy.signals.invitation_accepted``) and,
  for a person still on the default language, sets theirs to the worker's (M-06-T12);
- ``unlink(worker, *, by=None)`` — soft-deletes the live row (the user keeps their membership;
  self-service shows "not linked").
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.audit.service import record
from numo9.tenancy.context import current_org, org_context

from .models import PeopleError, Worker
from .selfservice_models import SelfServiceSettings, WorkerUser


def _live() -> QuerySet[WorkerUser]:
    return WorkerUser.objects.filter(deleted_at__isnull=True)


def live_link(worker: Worker) -> WorkerUser | None:
    """The live row of the worker (linked or invited)."""
    found: WorkerUser | None = (
        WorkerUser._base_manager.filter(worker_id=worker.pk, deleted_at__isnull=True)
        .select_related("user")
        .first()
    )
    return found


def user_of(worker: Any) -> Any:
    """The active user linked to ``worker`` (None when there is none)."""
    if worker is None or getattr(worker, "pk", None) is None:
        return None
    row = live_link(worker)
    if row is None or row.user is None or not row.user.is_active:
        return None
    return row.user


def link_of(user: Any, organisation: Any = None) -> WorkerUser | None:
    """The live link of ``user`` in the organisation (the current one by default)."""
    if not getattr(user, "is_authenticated", False):
        return None
    organisation = organisation or current_org()
    if organisation is None:
        return None
    found: WorkerUser | None = (
        WorkerUser._base_manager.filter(
            organisation_id=organisation.pk,
            user_id=user.pk,
            deleted_at__isnull=True,
            worker__deleted_at__isnull=True,
        )
        .select_related("worker", "worker__organisation", "user")
        .first()
    )
    return found


def worker_of(user: Any, organisation: Any = None) -> Worker | None:
    row = link_of(user, organisation)
    return row.worker if row is not None else None


def assert_own(worker: Worker, user: Any, field: str = "worker") -> None:
    """Self-service actions on ``worker`` are the linked user's only (``people.self_service.
    not_own``) — e.g. a direct-deposit submission with source self-service (M-04-T07)."""
    linked = user_of(worker)
    if linked is None or getattr(user, "pk", None) != linked.pk:
        raise _refuse(
            field,
            _("Only %(worker)s can do this in self-service, signed in with their own account."),
            "people.self_service.not_own",
            worker=worker.display_name,
        )


def settings_for(organisation: Any) -> SelfServiceSettings:
    with org_context(organisation):
        found: SelfServiceSettings | None = SelfServiceSettings.objects.filter(
            deleted_at__isnull=True
        ).first()
        if found is None:
            found = SelfServiceSettings(organisation=organisation)
            found.save()
        return found


def _refuse(field: str, message: Any, code: str, **params: Any) -> PeopleError:
    return PeopleError.on(field, message, code, **params)


def _has_access(user: Any, organisation: Any) -> bool:
    from numo9.tenancy.access import can_access

    return bool(can_access(user, organisation))


@transaction.atomic
def link(worker: Worker, user: Any, *, by: Any = None, invitation: Any = None) -> WorkerUser:
    """Link ``worker`` to ``user`` (module docstring)."""
    organisation = worker.organisation
    if user is None or not getattr(user, "is_active", False):
        raise _refuse("user", _("Choose an active user."), "people.self_service.user_required")
    if not _has_access(user, organisation):
        raise _refuse(
            "user",
            _("%(email)s has no access to this organisation. Invite them instead."),
            "people.self_service.not_member",
            email=user.email,
        )
    with org_context(organisation):
        taken = _live().filter(user=user).exclude(worker=worker).select_related("worker").first()
        if taken is not None:
            raise _refuse(
                "user",
                _("%(email)s is already linked to %(worker)s in this organisation."),
                "people.self_service.user_linked",
                email=user.email,
                worker=taken.worker.display_name,
            )
        row: WorkerUser | None = _live().select_for_update().filter(worker=worker).first()
        if row is not None and row.user_id is not None:
            if row.user_id == user.pk:
                return row
            raise _refuse(
                "worker",
                _("%(worker)s is already linked to another user. Remove that link first."),
                "people.self_service.worker_linked",
                worker=worker.display_name,
            )
        if row is None:
            row = WorkerUser(organisation=organisation, worker=worker, created_by=by)
        row.user = user
        row.linked_at = timezone.now()
        if invitation is not None:
            row.invitation = invitation
        row.save()
        record(
            "people.self_service.linked",
            obj=worker,
            meta={"user": str(user.public_id), "invitation": invitation is not None},
            actor=by or user,
        )
        return row


def _replace_pending(invitation: Any, by: Any) -> None:
    """A pending invitation of the worker is withdrawn before a new one is sent (whoever of HR
    sent it — the A-02 revoke would accept only its sender or an owner / admin)."""
    from numo9.audit.auth_events import invitation_event
    from numo9.tenancy.models import InvitationStatus

    if invitation is None or invitation.status != InvitationStatus.PENDING:
        return
    invitation.revoked_at = timezone.now()
    invitation.save(update_fields=["revoked_at", "updated_at"])
    invitation_event(
        "revoked",
        invitation,
        by=by,
        changes={"status": [InvitationStatus.PENDING, InvitationStatus.REVOKED]},
        reason="replaced",
    )


@transaction.atomic
def invite(worker: Worker, *, by: Any, email: str | None = None) -> tuple[WorkerUser, Any]:
    """Invite the worker to self-service (module docstring). Returns (row, issued invitation)."""
    from numo9.accounts.models import normalise_email
    from numo9.tenancy import invitations
    from numo9.tenancy.models import InvitationKind, OrganisationRole

    address = normalise_email(email or worker.email or "")
    if not address:
        raise _refuse(
            "email",
            _("Add the worker's email first: the invitation is sent there."),
            "people.self_service.email_required",
        )
    organisation = worker.organisation
    with org_context(organisation):
        row = _live().select_for_update().filter(worker=worker).first()
        if row is not None and row.user_id is not None:
            raise _refuse(
                "worker",
                _("%(worker)s already signs in to self-service."),
                "people.self_service.already_linked",
                worker=worker.display_name,
            )
        if row is not None and row.invitation_id is not None:
            _replace_pending(row.invitation, by)
        issued = invitations.create(
            inviter=by,
            kind=InvitationKind.ORGANISATION_USER,
            email=address,
            role=OrganisationRole.EMPLOYEE,
            target=organisation,
            authorised=True,  # the people API checked hr.worker.edit
        )
        if row is None:
            row = WorkerUser(organisation=organisation, worker=worker, created_by=by)
        row.email = address
        row.invitation = issued.invitation
        row.save()
        record(
            "people.self_service.invited",
            obj=worker,
            meta={"invitation": str(issued.invitation.public_id)},
            actor=by,
        )
        return row, issued


@transaction.atomic
def unlink(worker: Worker, *, by: Any = None) -> bool:
    with org_context(worker.organisation):
        row = _live().select_for_update().filter(worker=worker).first()
        if row is None:
            return False
        row.soft_delete()
        record(
            "people.self_service.unlinked",
            obj=worker,
            meta={"user": str(row.user.public_id) if row.user else None},
            actor=by,
        )
        return True


def complete_tour(row: WorkerUser) -> WorkerUser:
    if row.tour_completed_at is None:
        row.tour_completed_at = timezone.now()
        row.save(update_fields=["tour_completed_at", "updated_at"])
    return row


def on_invitation_accepted(sender: Any, invitation: Any, user: Any, **kwargs: Any) -> None:
    """A-02 acceptance (``numo9.tenancy.signals.invitation_accepted``) → link the worker the
    invitation was sent for; the employee's language becomes the person's default (M-06-T12)."""
    if getattr(invitation, "organisation_id", None) is None:
        return
    with org_context(invitation.organisation):
        rows = list(
            WorkerUser.objects.filter(
                invitation_id=invitation.pk, deleted_at__isnull=True, user__isnull=True
            ).select_related("worker", "worker__organisation")
        )
        for row in rows:
            link(row.worker, user, by=user, invitation=invitation)
            language_default(user, row.worker)


def language_default(user: Any, worker: Worker) -> None:
    """A person who hasn't chosen a language reads self-service in the employee's (EN / FR,
    M-06-T12): their ``locale`` follows the worker's language while it is still the default
    (English); a person who already chose French keeps it."""
    from numo9.accounts.models import Locale

    if worker.language and user.locale == Locale.EN_CA and worker.language != Locale.EN_CA:
        user.locale = worker.language
        user.save(update_fields=["locale"])


__all__ = [
    "complete_tour",
    "invite",
    "language_default",
    "assert_own",
    "link",
    "link_of",
    "live_link",
    "on_invitation_accepted",
    "settings_for",
    "unlink",
    "user_of",
    "worker_of",
]
