"""Time entry workflow (J-02-T06): submit → approve or reject; unapprove.

=============  ===========================================================================
submit         a draft or rejected entry → Submitted (its rates are kept from now on). A running
               timer is stopped first, never submitted. Submitting an entry that is already
               submitted or approved changes nothing (the edge case "duplicate submission")
approve        a submitted entry → Approved: the time is **recorded once** — it counts as the
               project's time at cost (J-01 P&L) from then on. Approving it again changes nothing
reject         a submitted entry → Rejected with the reason (required): the person sees it, edits
               the entry (back to Draft, ``reopen_rejected``) and submits it again
unapprove      an approved entry → Draft, so it can be edited (the edge case "edit after
               approval"); billed time (J-03) can't be unapproved
=============  ===========================================================================

**Approver ≠ submitter.** Approving, rejecting and unapproving need the approve permission
(``accounting.time.approve``, A-03 roles) and are refused on time the approver owns, submitted or
entered (``timesheets.entry.self_approval``) — whatever their role: self-approval is impossible.

Every action takes many entries at once (the inbox's bulk approve) under row locks, and answers
an ``Outcome``: the entries changed and, per entry left as it was, why (``code`` and message).
Each change is audited through the entry's field diffs.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import EDITABLE_STATUSES, TimeEntry, TimeEntryStatus
from .permissions import TIME_APPROVE

REASON_MAX = 2000


@dataclass
class Outcome:
    done: list[TimeEntry] = field(default_factory=list)
    skipped: list[dict[str, str]] = field(default_factory=list)

    def skip(self, entry: TimeEntry, code: str, message: str) -> None:
        self.skipped.append({"id": str(entry.public_id), "code": code, "detail": message})


class TimesheetRefused(Exception):
    """A workflow action refused as a whole (no reason given, no permission)."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.message, self.code = message, code


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _locked(organisation: Any, entries: Iterable[TimeEntry]) -> list[TimeEntry]:
    ids = sorted({e.pk for e in entries})
    rows = (
        TimeEntry._base_manager.select_for_update()
        .filter(organisation=organisation, pk__in=ids, deleted_at__isnull=True)
        .order_by("pk")
    )
    return list(rows)


def authors(entry: TimeEntry) -> set[Any]:
    """The people who may never approve the entry: its person, submitter and creator."""
    return {entry.user_id, entry.submitted_by_id, entry.created_by_id} - {None}


def may_approve(user: Any, organisation: Any) -> bool:
    from numo9.rbac.resolver import has_perm

    person = _person(user)
    return person is not None and has_perm(person, organisation, TIME_APPROVE.key)


def submit(organisation: Any, entries: Iterable[TimeEntry], user: Any) -> Outcome:
    person = _person(user)
    outcome = Outcome()
    now = timezone.now()
    with org_context(organisation), transaction.atomic():
        for entry in _locked(organisation, entries):
            if entry.is_running:
                outcome.skip(
                    entry,
                    "timesheets.entry.running",
                    _("Stop the timer before submitting its time."),
                )
            elif entry.status not in EDITABLE_STATUSES:
                outcome.skip(
                    entry,
                    "timesheets.entry.already_submitted",
                    _("This time has already been submitted."),
                )
            else:
                entry.status = TimeEntryStatus.SUBMITTED
                entry.submitted_by, entry.submitted_at = person, now
                entry.decided_by, entry.decided_at, entry.rejection_reason = None, None, ""
                entry.save()
                outcome.done.append(entry)
    return outcome


def _decide(
    organisation: Any,
    entries: Iterable[TimeEntry],
    user: Any,
    wanted: str,
    action: Any,
) -> Outcome:
    person = _person(user)
    if not may_approve(person, organisation):
        raise TimesheetRefused(
            _("You don't have permission to approve time."), "timesheets.entry.no_permission"
        )
    outcome = Outcome()
    with org_context(organisation), transaction.atomic():
        for entry in _locked(organisation, entries):
            if person.pk in authors(entry):
                outcome.skip(
                    entry,
                    "timesheets.entry.self_approval",
                    _("This is your own time: someone else must approve it."),
                )
            elif entry.status != wanted:
                outcome.skip(entry, *_wrong_status(entry, wanted))
            else:
                action(entry, person)
                entry.save()
                outcome.done.append(entry)
    return outcome


def _wrong_status(entry: TimeEntry, wanted: str) -> tuple[str, str]:
    if entry.status == TimeEntryStatus.BILLED:
        return "timesheets.entry.billed", _("This time is already billed.")
    if wanted == TimeEntryStatus.APPROVED:
        return "timesheets.entry.not_approved", _("This time isn't approved.")
    if entry.status == TimeEntryStatus.APPROVED:
        return "timesheets.entry.already_approved", _("This time is already approved.")
    return "timesheets.entry.not_submitted", _("This time isn't waiting for approval.")


def approve(organisation: Any, entries: Iterable[TimeEntry], user: Any) -> Outcome:
    def act(entry: TimeEntry, person: Any) -> None:
        entry.status = TimeEntryStatus.APPROVED
        entry.decided_by, entry.decided_at = person, timezone.now()

    return _decide(organisation, entries, user, TimeEntryStatus.SUBMITTED, act)


def reject(
    organisation: Any,
    entries: Iterable[TimeEntry],
    user: Any,
    reason: str = "",
    reasons: Mapping[Any, str] | None = None,
) -> Outcome:
    """Reject with ``reason`` for all, or ``reasons`` per entry public id (each required)."""
    chosen = list(entries)
    per_entry = {str(k): (v or "").strip() for k, v in (reasons or {}).items()}
    common = (reason or "").strip()
    for entry in chosen:
        if not (per_entry.get(str(entry.public_id)) or common):
            raise TimesheetRefused(
                _("Say why the time is rejected: the person sees the reason."),
                "timesheets.entry.reason_required",
            )

    def act(entry: TimeEntry, person: Any) -> None:
        entry.status = TimeEntryStatus.REJECTED
        entry.decided_by, entry.decided_at = person, timezone.now()
        entry.rejection_reason = (per_entry.get(str(entry.public_id)) or common)[:REASON_MAX]

    return _decide(organisation, chosen, user, TimeEntryStatus.SUBMITTED, act)


def unapprove(organisation: Any, entries: Iterable[TimeEntry], user: Any) -> Outcome:
    def act(entry: TimeEntry, person: Any) -> None:
        entry.status = TimeEntryStatus.DRAFT
        entry.submitted_by, entry.submitted_at = None, None
        entry.decided_by, entry.decided_at = None, None

    return _decide(organisation, entries, user, TimeEntryStatus.APPROVED, act)


def reopen_rejected(entry: TimeEntry) -> TimeEntry:
    """Editing a rejected entry sends it back to Draft (the reason stays until it is submitted
    again)."""
    if entry.status == TimeEntryStatus.REJECTED:
        entry.status = TimeEntryStatus.DRAFT
    return entry
