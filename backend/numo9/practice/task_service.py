"""Staff task service (O-06-T03): create, move, assign (with the access check), complete and the
idempotent ``generate`` the generators (O-06-T04) call.

- **Who may be assigned:** an active (not suspended) member of the task's practice; when the task
  names an organisation, the member must be able to access it (A-01 resolver: practice admins
  every client the practice actively serves, staff those they are assigned to directly or
  through a V-02 group) — ``may_assign``. Anything else is refused with
  ``practice.task.assignee_no_access`` (``practice.task.assignee`` for someone outside the
  practice). The check is evaluated against the database on every call.
- **Who may create / change:** the acting user must work on the task's organisation
  (``engagements.may_work_on`` — the organisations the practice serves that they may access);
  practice tasks without an organisation are open to every member (the API checks permissions).
- **Status:** ``move(task, status)`` — any of to do / doing / waiting / done; ``done`` stamps
  ``completed_at``, leaving ``done`` clears it (the DB check keeps both in step). ``complete`` /
  ``reopen`` are the shortcuts.
- **Generate:** ``generate(practice, source_type, source_id, …)`` returns ``(task, created)``:
  the existing task of that source when there is one (never a second — the unique constraint
  backs it up against a concurrent run), else a new one. A proposed assignee without access is
  dropped (the task is created unassigned) rather than failing the generator.

Every change is a ``save`` of the ``AuditedModel`` (field diff in the audit log) plus one named
event (``audit``, O-06-T12) in the organisation's log (the practice's for its own tasks):
``practice.task.created`` (source, assignee), ``updated`` (the fields), ``moved`` (before /
after), ``assigned`` (before / after), ``deleted`` (API), ``auto_completed`` /
``reopened_by_source`` (``task_rules``), ``needs_reassignment`` (``task_access``) and
``bulk_reassigned`` (bulk API).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.models import Organisation, Practice, PracticeAssignment, PracticeMember

from .engagements import may_work_on
from .models import PracticeTask, TaskPriority, TaskSource, TaskStatus

#: ``hook(task, before, after, user)`` after a task's status changes (O-06-T12 audit, T05 rules).
STATUS_HOOKS: list[Any] = []


def _refuse(field: str, message: str, code: str) -> ValidationError:
    return ValidationError({field: [ValidationError(message, code=code)]})


def audit(action: str, task: PracticeTask, *, user: Any = None, **meta: Any) -> None:
    """One named audit event ``practice.task.<action>`` — in the organisation's log when the task
    names one, else in the practice's."""
    from numo9.audit.service import record

    record(
        f"practice.task.{action}",
        obj=task,
        organisation=task.organisation,
        practice=task.practice,
        actor=user if getattr(user, "is_authenticated", False) else None,
        meta={"title": task.title, "source": task.source_type, **meta},
    )


def may_assign(member: PracticeMember | None, practice: Practice, organisation: Any) -> bool:
    """Whether ``member`` may be the assignee of a task of ``practice`` for ``organisation``."""
    if member is None:
        return True
    if member.practice_id != practice.pk or member.suspended_at is not None:
        return False
    if organisation is None:
        return True
    from .engagements import served_organisations

    return served_organisations(practice, member.user).filter(pk=organisation.pk).exists()


def _check_assignee(practice: Practice, organisation: Any, member: PracticeMember | None) -> None:
    if member is None:
        return
    if member.practice_id != practice.pk:
        raise _refuse("assignee", _("Choose a member of the practice."), "practice.task.assignee")
    if not may_assign(member, practice, organisation):
        raise _refuse(
            "assignee",
            _("This person can't access the organisation, so the task can't be assigned to them."),
            "practice.task.assignee_no_access",
        )


def _check_organisation(practice: Practice, organisation: Any, user: Any) -> None:
    if organisation is None or user is None:
        return
    if not may_work_on(practice, user, organisation):
        raise _refuse(
            "organisation",
            _("Choose an organisation this practice serves and you're assigned to."),
            "practice.task.not_served",
        )


def _full_clean(task: PracticeTask) -> None:
    from numo9.tenancy.context import practice_context

    with practice_context(task.practice):
        task.full_clean(exclude=["practice", "created_by", "assignee", "organisation"])


def _stamp(task: PracticeTask, status: str, now: dt.datetime | None = None) -> None:
    task.status = status
    if status == TaskStatus.DONE:
        task.completed_at = task.completed_at or now or timezone.now()
    else:
        task.completed_at = None


@transaction.atomic
def create_task(
    practice: Practice,
    *,
    title: str,
    user: Any = None,
    organisation: Organisation | None = None,
    assignee: PracticeMember | None = None,
    description: str = "",
    due_date: dt.date | None = None,
    priority: str = TaskPriority.NORMAL,
    status: str = TaskStatus.TODO,
    checklist: list[dict[str, Any]] | None = None,
    source_type: str = TaskSource.MANUAL,
    source_id: str = "",
    source_label: str = "",
    check_access: bool = True,
) -> PracticeTask:
    """A new task (``user`` = the person creating it; ``check_access=False`` for generators)."""
    if check_access:
        _check_organisation(practice, organisation, user)
    _check_assignee(practice, organisation, assignee)
    task = PracticeTask(
        practice=practice,
        organisation=organisation,
        title=" ".join((title or "").split())[:200],
        description=description or "",
        assignee=assignee,
        due_date=due_date,
        priority=priority,
        checklist=checklist or [],
        source_type=source_type,
        source_id=source_id,
        source_label=(source_label or "")[:300],
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    _stamp(task, status)
    _full_clean(task)
    task.save()
    audit("created", task, user=user, assignee=_who(assignee))
    return task


def _who(member: PracticeMember | None) -> str | None:
    return str(member.user.public_id) if member is not None else None


EDITABLE = ("title", "description", "due_date", "priority", "checklist")


@transaction.atomic
def update(task: PracticeTask, *, user: Any = None, **fields: Any) -> PracticeTask:
    """Change the task's own fields (title, description, due date, priority, checklist)."""
    unknown = set(fields) - set(EDITABLE)
    if unknown:
        raise ValueError(f"Not editable: {', '.join(sorted(unknown))}")
    changed: list[str] = []
    for name, value in fields.items():
        if name == "title":
            value = " ".join((value or "").split())[:200]
        if getattr(task, name) != value:
            changed.append(name)
        setattr(task, name, value)
    _full_clean(task)
    if not changed:
        return task
    task.save()
    audit("updated", task, user=user, fields=changed)
    return task


@transaction.atomic
def move(
    task: PracticeTask, status: str, *, user: Any = None, now: dt.datetime | None = None
) -> PracticeTask:
    """Move the task to another column (status)."""
    if status not in TaskStatus.values:
        raise _refuse("status", _("Choose a valid status."), "practice.task.status")
    before = task.status
    if before == status:
        return task
    _stamp(task, status, now)
    task.save()
    audit("moved", task, user=user, before=before, after=status)
    for hook in STATUS_HOOKS:
        hook(task, before, status, user)
    return task


def complete(
    task: PracticeTask, *, user: Any = None, now: dt.datetime | None = None
) -> PracticeTask:
    return move(task, TaskStatus.DONE, user=user, now=now)


def reopen(task: PracticeTask, *, user: Any = None) -> PracticeTask:
    return move(task, TaskStatus.TODO, user=user)


@transaction.atomic
def assign(task: PracticeTask, member: PracticeMember | None, *, user: Any = None) -> PracticeTask:
    """Assign the task to ``member`` (``None`` = unassigned); refused when the member can't access
    the task's organisation (``practice.task.assignee_no_access``)."""
    _check_assignee(task.practice, task.organisation, member)
    before = task.assignee
    if before == member and not _flagged(task):
        return task
    task.assignee = member
    _clear_flag(task)
    task.save()
    audit("assigned", task, user=user, before=_who(before), after=_who(member))
    return task


def _flagged(task: PracticeTask) -> bool:
    return bool(getattr(task, "needs_reassignment", False))


def _clear_flag(task: PracticeTask) -> None:
    if hasattr(task, "needs_reassignment"):
        task.needs_reassignment = False


def default_assignee(
    practice: Practice, organisation: Organisation | None
) -> PracticeMember | None:
    """The organisation's first directly assigned, active staff member (lowest id) — the person a
    generated task goes to when its source names nobody; None when there is none."""
    if organisation is None:
        return None
    assignment = (
        PracticeAssignment.objects.filter(practice=practice, organisation=organisation, active=True)
        .prefetch_related("assigned_staff")
        .first()
    )
    if assignment is None:
        return None
    staff = [m for m in assignment.assigned_staff.all() if m.suspended_at is None]
    return min(staff, key=lambda m: m.pk) if staff else None


def generate(
    practice: Practice,
    source_type: str,
    source_id: str,
    *,
    title: str,
    organisation: Organisation | None = None,
    assignee: PracticeMember | None = None,
    due_date: dt.date | None = None,
    source_label: str = "",
    description: str = "",
    priority: str = TaskPriority.NORMAL,
) -> tuple[PracticeTask, bool]:
    """The task of the source: the existing one, or a new one (``created`` True)."""
    if source_type == TaskSource.MANUAL or not source_id:
        raise ValueError("generate() needs a source")
    existing = existing_for(practice, source_type, source_id)
    if existing is not None:
        return existing, False
    if not may_assign(assignee, practice, organisation):
        assignee = None
    try:
        with transaction.atomic():
            task = create_task(
                practice,
                title=title or source_label,
                organisation=organisation,
                assignee=assignee,
                description=description,
                due_date=due_date,
                priority=priority,
                source_type=source_type,
                source_id=source_id,
                source_label=source_label or title,
                check_access=False,
            )
    except IntegrityError:  # made by a concurrent run of the same generator
        found = existing_for(practice, source_type, source_id)
        if found is None:
            raise
        return found, False
    return task, True


def existing_for(practice: Practice, source_type: str, source_id: str) -> PracticeTask | None:
    found: PracticeTask | None = (
        PracticeTask.objects.for_practice(practice)
        .filter(source_type=source_type, source_id=source_id)
        .first()
    )
    return found


def tasks_of_source(practice_id: int | None, source_type: str, source_id: str) -> Any:
    """The live tasks generated from one source (every practice when ``practice_id`` is None)."""
    rows = PracticeTask._base_manager.filter(
        source_type=source_type, source_id=source_id, deleted_at__isnull=True
    )
    return rows if practice_id is None else rows.filter(practice_id=practice_id)
