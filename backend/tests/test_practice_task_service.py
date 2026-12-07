"""O-06-T03 — task service: create, move, assign with the access check, complete, idempotent
generate from a source.

Acceptance: assigning a task to a user without access to its organisation is refused
(``practice.task.assignee_no_access``).
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.practice import task_service
from numo9.practice.models import PracticeTask, TaskSource, TaskStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import PracticeRole
from tests.practice_helpers import EngagementWorld
from tests.workspace_helpers import member, practice, user

pytestmark = pytest.mark.django_db


@pytest.fixture
def w() -> EngagementWorld:
    return EngagementWorld()


def _code(error: ValidationError, field: str) -> str:
    return str(error.error_dict[field][0].code)


def test_assign_to_user_without_org_access_is_refused(w: EngagementWorld) -> None:
    task = task_service.create_task(
        w.firm, title="Reconcile November", organisation=w.maple, user=w.sam
    )
    # Kim is an accountant of the practice but isn't assigned to Maple & Pine
    with pytest.raises(ValidationError) as caught:
        task_service.assign(task, w.kim_member, user=w.sam)
    assert _code(caught.value, "assignee") == "practice.task.assignee_no_access"
    task.refresh_from_db()
    assert task.assignee is None
    # nor at creation
    with pytest.raises(ValidationError) as caught:
        task_service.create_task(
            w.firm, title="x", organisation=w.maple, assignee=w.kim_member, user=w.sam
        )
    assert _code(caught.value, "assignee") == "practice.task.assignee_no_access"
    # Sam (assigned) and the practice admin (practice-wide) may be assigned
    task_service.assign(task, w.sam_member, user=w.sam)
    admin = w.firm.members.get(user=w.admin_user)
    task_service.assign(task, admin, user=w.sam)
    assert PracticeTask.objects.for_practice(w.firm).get().assignee == admin
    # someone of another practice, a suspended member
    other = member(practice("Other CPA"), user("x@other.ca"), PracticeRole.ACCOUNTANT)
    with pytest.raises(ValidationError) as caught:
        task_service.assign(task, other)
    assert _code(caught.value, "assignee") == "practice.task.assignee"
    w.sam_member.suspended_at = timezone.now()
    w.sam_member.save()
    with pytest.raises(ValidationError):
        task_service.assign(task, w.sam_member)
    # a practice task without organisation: any active member
    own = task_service.create_task(w.firm, title="Newsletter", assignee=w.kim_member, user=w.kim)
    assert own.assignee == w.kim_member


def test_create_needs_a_served_organisation_the_user_works_on(w: EngagementWorld) -> None:
    with pytest.raises(ValidationError) as caught:
        task_service.create_task(w.firm, title="x", organisation=w.maple, user=w.kim)
    assert _code(caught.value, "organisation") == "practice.task.not_served"
    with pytest.raises(ValidationError) as caught:
        task_service.create_task(w.firm, title="   ", user=w.sam)
    assert "title" in caught.value.message_dict
    task = task_service.create_task(
        w.firm,
        title="  Q3   GST/HST ",
        organisation=w.maple,
        assignee=w.sam_member,
        user=w.sam,
        due_date=dt.date(2026, 12, 11),
        checklist=[{"label": "Import lines", "done": False}],
    )
    assert (task.title, task.status, task.created_by) == ("Q3 GST/HST", "todo", w.sam)
    with org_context(w.maple):
        assert AuditEvent.objects.filter(action="practice.task.created").exists()


def test_move_complete_reopen(w: EngagementWorld) -> None:
    task = task_service.create_task(w.firm, title="T2", organisation=w.maple, user=w.sam)
    task_service.move(task, TaskStatus.DOING, user=w.sam)
    task_service.move(task, TaskStatus.WAITING, user=w.sam)
    assert PracticeTask.objects.for_practice(w.firm).get().completed_at is None
    moment = timezone.now()
    task_service.complete(task, user=w.sam, now=moment)
    task.refresh_from_db()
    assert (task.status, task.completed_at) == ("done", moment)
    task_service.complete(task, user=w.sam)  # already done: nothing changes
    task.refresh_from_db()
    assert task.completed_at == moment
    task_service.reopen(task, user=w.sam)
    row = PracticeTask.objects.for_practice(w.firm).get(pk=task.pk)
    assert (row.status, row.completed_at) == ("todo", None)
    with pytest.raises(ValidationError):
        task_service.move(task, "later")
    with org_context(w.maple):
        moves = list(AuditEvent.objects.filter(action="practice.task.moved").order_by("pk"))
    assert [(e.meta["before"], e.meta["after"]) for e in moves] == [
        ("todo", "doing"),
        ("doing", "waiting"),
        ("waiting", "done"),
        ("done", "todo"),
    ]


def test_update_fields(w: EngagementWorld) -> None:
    task = task_service.create_task(w.firm, title="T2", user=w.sam)
    task_service.update(task, title="T2 2026", priority="high", checklist=[{"label": "a"}])
    task.refresh_from_db()
    assert (task.title, task.priority, task.checklist) == (
        "T2 2026",
        "high",
        [{"label": "a", "done": False}],
    )
    with pytest.raises(ValidationError):
        task_service.update(task, priority="asap")
    with pytest.raises(ValueError):
        task_service.update(task, status="done")


def test_generate_is_idempotent_per_source(w: EngagementWorld) -> None:
    first, created = task_service.generate(
        w.firm,
        TaskSource.DEADLINE,
        "d-1",
        title="GST/HST return Q3",
        organisation=w.maple,
        assignee=w.sam_member,
        due_date=dt.date(2026, 10, 31),
    )
    assert created and first.assignee == w.sam_member and first.source_label == "GST/HST return Q3"
    again, created = task_service.generate(
        w.firm, TaskSource.DEADLINE, "d-1", title="changed", organisation=w.maple
    )
    assert (again.pk, created) == (first.pk, False)
    # a proposed assignee without access: created unassigned, not refused
    other, created = task_service.generate(
        w.firm, TaskSource.DEADLINE, "d-2", title="QST", organisation=w.maple, assignee=w.kim_member
    )
    assert created and other.assignee is None
    assert PracticeTask.objects.for_practice(w.firm).count() == 2
    with pytest.raises(ValueError):
        task_service.generate(w.firm, TaskSource.MANUAL, "", title="x")


def test_default_assignee(w: EngagementWorld) -> None:
    assert task_service.default_assignee(w.firm, w.maple) == w.sam_member
    assert task_service.default_assignee(w.firm, w.erable) is None
    assert task_service.default_assignee(w.firm, None) is None
