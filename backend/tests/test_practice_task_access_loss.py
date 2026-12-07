"""O-06-T06 — access-loss handler: when an assignee loses access to a task's organisation, the
task is flagged "needs reassignment" (assignee cleared) within the same request.

Acceptance: the flag is set in the request that removes the access (the staff API's unassign),
not by a later job. Also: practice assignment deactivated, member suspended, group access
removed; tasks of organisations still reachable and done tasks are untouched; assigning someone
with access clears the flag.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.practice import task_service
from numo9.practice.models import PracticeTask
from numo9.staff.members import suspend
from numo9.tenancy.context import org_context
from numo9.tenancy.models import PracticeAssignment
from numo9.workspace.groups import add_organisation, assign_staff, create_group, remove_organisation
from tests.practice_helpers import EngagementWorld
from tests.workspace_helpers import client_org

pytestmark = pytest.mark.django_db


@pytest.fixture
def w() -> EngagementWorld:
    return EngagementWorld()


def _task(w: EngagementWorld, org: Any, member: Any, title: str = "Reconcile") -> PracticeTask:
    return task_service.create_task(
        w.firm, title=title, organisation=org, assignee=member, user=w.admin_user
    )


def _state(task: PracticeTask) -> tuple[Any, bool]:
    row = PracticeTask.objects.for_practice(task.practice).get(pk=task.pk)
    return row.assignee, row.needs_reassignment


def test_flag_set_within_the_unassign_request(w: EngagementWorld) -> None:
    task = _task(w, w.maple, w.sam_member)
    own = _task(w, None, w.sam_member, "Newsletter")  # practice task: no organisation
    done = _task(w, w.maple, w.sam_member, "Filed")
    task_service.complete(done)
    browser = Client()
    browser.force_login(w.admin_user)
    answer = browser.delete(
        f"/api/v1/practice/staff/{w.sam.public_id}/organisations/{w.maple.public_id}"
        f"?practice={w.firm.public_id}"
    )
    assert answer.status_code == 200, answer.content
    # no job ran: the request itself flagged it
    assert _state(task) == (None, True)
    assert _state(own) == (w.sam_member, False)
    assert _state(done) == (w.sam_member, False)
    with org_context(w.maple):
        event = AuditEvent.objects.get(action="practice.task.needs_reassignment")
    assert event.meta["former_assignee"] == str(w.sam.public_id)
    # assigning someone with access clears it
    admin = w.firm.members.get(user=w.admin_user)
    task_service.assign(task, admin, user=w.admin_user)
    assert _state(task) == (admin, False)


def test_practice_assignment_deactivated(w: EngagementWorld) -> None:
    task = _task(w, w.maple, w.sam_member)
    assignment = PracticeAssignment.objects.get(practice=w.firm, organisation=w.maple)
    assignment.active = False
    assignment.save()
    assert _state(task) == (None, True)


def test_bulk_deactivation_is_caught(w: EngagementWorld) -> None:
    task = _task(w, w.maple, w.sam_member)
    PracticeAssignment.objects.filter(practice=w.firm, organisation=w.maple).update(active=False)
    assert _state(task) == (None, True)


def test_suspended_member(w: EngagementWorld) -> None:
    task = _task(w, w.maple, w.sam_member)
    other = client_org(w.firm, "Birch Dental", staff=[w.sam_member])
    second = _task(w, other, w.sam_member, "Birch")
    suspend(w.sam_member, by=w.admin_user)
    assert _state(task) == (None, True) and _state(second) == (None, True)


def test_group_access_removed(w: EngagementWorld) -> None:
    birch = client_org(w.firm, "Birch Dental")
    group = create_group(w.firm, "Dental clients")
    add_organisation(group, birch)
    assign_staff(group, w.kim_member, role="accountant")
    task = _task(w, birch, w.kim_member)
    still = _task(w, w.maple, w.sam_member)
    remove_organisation(group, birch)
    assert _state(task) == (None, True)
    assert _state(still) == (w.sam_member, False)
