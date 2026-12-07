"""Access-loss handler (O-06-T06): a task whose assignee can no longer access its organisation is
flagged **needs reassignment** — in the same request that removed the access.

Access to an organisation (A-01 resolver) can end by: the member taken off the organisation's
practice assignment (``assigned_staff`` ``m2m_changed``), the practice assignment deactivated or
removed, the member suspended or removed, a V-02 group assignment / group membership / group
removed, or a bulk write of access rows (``access_rows_changed``). Each of those signals re-checks
the open, assigned tasks of the practice concerned (``recheck``) synchronously: for each assignee,
the organisations they may still work on (``engagements.served_organisations`` — evaluated
against the database after the V-02 group cache is bumped) decide; a task of another organisation
gets ``needs_reassignment = True`` and its assignee cleared (the wireframe's "— (lost access)"),
with the named audit event ``practice.task.needs_reassignment`` naming the former assignee.
Assigning someone with access (``task_service.assign``) clears the flag.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from django.db.models.signals import m2m_changed, post_delete, post_save

from numo9.tenancy.models import PracticeAssignment, PracticeMember

from .models import PracticeTask, TaskStatus


def _open_assigned(practice_ids: Iterable[int] | None) -> Any:
    rows = (
        PracticeTask._base_manager.filter(
            deleted_at__isnull=True,
            assignee__isnull=False,
            organisation__isnull=False,
        )
        .exclude(status=TaskStatus.DONE)
        .select_related("assignee__user", "practice", "organisation")
    )
    return rows if practice_ids is None else rows.filter(practice_id__in=list(practice_ids))


def recheck(practice_ids: Iterable[int] | None = None) -> int:
    """Flag the open tasks (of these practices, else all) whose assignee lost access; answers how
    many were flagged."""
    from numo9.workspace.access import bump

    from . import task_service
    from .engagements import served_organisations

    bump()  # the group cache must not answer for the access just removed
    by_member: dict[int, list[PracticeTask]] = defaultdict(list)
    for task in _open_assigned(practice_ids):
        by_member[task.assignee_id].append(task)
    flagged = 0
    for tasks in by_member.values():
        member = tasks[0].assignee
        if member is None:
            continue
        allowed: set[int] = set()
        if member.suspended_at is None:
            allowed = set(
                served_organisations(tasks[0].practice, member.user).values_list("pk", flat=True)
            )
        for task in tasks:
            if task.organisation_id in allowed:
                continue
            task.assignee = None
            task.needs_reassignment = True
            task.save(update_fields=["assignee", "needs_reassignment", "updated_at"])
            task_service.audit(
                "needs_reassignment", task, former_assignee=str(member.user.public_id)
            )
            flagged += 1
    return flagged


# ---- signals ------------------------------------------------------------------------------------


def _practice_of(instance: Any) -> int | None:
    if isinstance(instance, (PracticeAssignment, PracticeMember)):
        return int(instance.practice_id)
    group_id = getattr(instance, "group_id", None)
    if group_id is not None:
        from numo9.workspace.models import OrgGroup

        found = OrgGroup.objects.filter(pk=group_id).values_list("practice_id", flat=True).first()
        return int(found) if found is not None else None  # gone with its group: check all
    practice_id = getattr(instance, "practice_id", None)
    return int(practice_id) if practice_id is not None else None


def _changed(sender: Any, instance: Any, **kwargs: Any) -> None:
    if kwargs.get("raw"):
        return
    practice_id = _practice_of(instance)
    recheck(None if practice_id is None else [practice_id])


def _staff_changed(sender: Any, instance: Any, action: str, **kwargs: Any) -> None:
    if action not in ("post_remove", "post_clear"):
        return
    recheck([int(instance.practice_id)])


def _bulk_changed(sender: Any, **kwargs: Any) -> None:
    recheck(None)


def connect() -> None:
    """Subscribe to every change that can end access (``PracticeConfig.ready``)."""
    from numo9.tenancy.models import access_rows_changed
    from numo9.workspace.models import GroupStaffAssignment, OrgGroup, OrgGroupMembership

    uid = "numo9.practice.task_access"
    m2m_changed.connect(
        _staff_changed,
        sender=PracticeAssignment.assigned_staff.through,
        dispatch_uid=f"{uid}.staff",
    )
    access_rows_changed.connect(_bulk_changed, dispatch_uid=f"{uid}.bulk")
    for model in (PracticeAssignment, PracticeMember, GroupStaffAssignment, OrgGroupMembership):
        post_save.connect(_changed, sender=model, dispatch_uid=f"{uid}.{model.__name__}.save")
        post_delete.connect(_changed, sender=model, dispatch_uid=f"{uid}.{model.__name__}.delete")
    post_delete.connect(_changed, sender=OrgGroup, dispatch_uid=f"{uid}.OrgGroup.delete")
