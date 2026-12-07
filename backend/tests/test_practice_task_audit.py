"""O-06-T12 — audit hooks of staff tasks.

Every step of a task's life is one named event: in the organisation's audit log when the task is
for a client (its hash chain), in the practice's when it is the practice's own — created (with its
source), updated (the fields), moved, assigned, deleted, auto_completed, needs_reassignment and
bulk_reassigned; an update that changes nothing writes nothing.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.practice import task_service
from numo9.practice.models import TaskSource
from numo9.tenancy.context import org_context
from numo9.tenancy.models import PracticeAssignment
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


@pytest.fixture
def w() -> EngagementWorld:
    return EngagementWorld()


def _org_events(org: Any) -> list[AuditEvent]:
    with org_context(org):
        return list(AuditEvent.objects.filter(action__startswith="practice.task.").order_by("pk"))


def test_every_step_is_audited_in_the_organisations_log(w: EngagementWorld) -> None:
    task = task_service.create_task(
        w.firm, title="Q3 GST/HST", organisation=w.maple, assignee=w.sam_member, user=w.sam
    )
    task_service.update(task, user=w.sam, priority="high", title="Q3 GST/HST")  # title unchanged
    task_service.update(task, user=w.sam, priority="high")  # nothing changes: no event
    task_service.move(task, "doing", user=w.sam)
    admin = w.firm.members.get(user=w.admin_user)
    task_service.assign(task, admin, user=w.sam)
    browser = Client()
    browser.force_login(w.admin_user)
    browser.post(
        "/api/v1/practice/tasks/bulk-reassign",
        {
            "practice": str(w.firm.public_id),
            "tasks": [str(task.public_id)],
            "assignee": str(w.sam.public_id),
            "confirm": True,
        },
        content_type="application/json",
    )
    PracticeAssignment.objects.get(practice=w.firm, organisation=w.maple).assigned_staff.remove(
        w.sam_member
    )
    generated, _ = task_service.generate(
        w.firm, TaskSource.DEADLINE, "d-1", title="QST", organisation=w.maple
    )
    browser.delete(f"/api/v1/practice/tasks/{generated.public_id}?practice={w.firm.public_id}")
    events = _org_events(w.maple)
    assert [e.action.removeprefix("practice.task.") for e in events] == [
        "created",
        "updated",
        "moved",
        "assigned",
        "assigned",
        "bulk_reassigned",
        "needs_reassignment",
        "created",
        "deleted",
    ]
    assert events[1].meta["fields"] == ["priority"]
    assert (events[2].meta["before"], events[2].meta["after"]) == ("todo", "doing")
    assert events[4].actor_user == w.admin_user and events[5].actor_user == w.admin_user
    assert events[6].meta["former_assignee"] == str(w.sam.public_id)
    assert events[7].meta["source"] == "deadline"
    assert all(e.practice == w.firm for e in events)


def test_practice_tasks_are_audited_in_the_practices_log(w: EngagementWorld) -> None:
    task_service.create_task(w.firm, title="Newsletter", user=w.kim)
    found = AuditEvent.objects.unscoped(reason="test: the practice's own audit events").filter(
        action="practice.task.created", practice=w.firm, organisation__isnull=True
    )
    assert [e.meta["title"] for e in found] == ["Newsletter"]
    assert _org_events(w.maple) == []
