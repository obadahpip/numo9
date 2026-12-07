"""O-06-T11 — workload widget data for V-04: open tasks per staff member and overdue.

Acceptance: each member's counts equal the task list opened by the widget's drill-down
(``staff=<member>`` + open statuses, read by the same viewer). Also: done tasks don't count,
overdue follows the organisation's time zone, a viewer counts only what they may see.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.practice import task_service
from numo9.tenancy.models import PracticeMember
from numo9.workspace.dashboard import ALL, DashboardContext, answer_all
from tests.practice_helpers import EngagementWorld
from tests.workspace_helpers import client_org

pytestmark = pytest.mark.django_db


@pytest.fixture
def w() -> EngagementWorld:
    return EngagementWorld()


def _workload(person: Any, w: EngagementWorld) -> dict[str, dict[str, Any]]:
    member = PracticeMember.objects.get(practice=w.firm, user=person)
    ctx = DashboardContext(user=person, practice=w.firm, member=member, scope=ALL)
    (widget,) = [x for x in answer_all(ctx) if x["key"] == "workload"]
    assert widget["status"] == "ok"
    return {item["name"]: item for item in widget["items"]}


def _list(person: Any, w: EngagementWorld, staff: Any) -> Any:
    browser = Client()
    browser.force_login(person)
    url = (
        f"/api/v1/practice/tasks?practice={w.firm.public_id}&staff={staff}"
        "&status=todo&status=doing&status=waiting"
    )
    return browser.get(url).json()


def _make(w: EngagementWorld) -> None:
    today = timezone.localdate()
    admin = w.firm.members.get(user=w.admin_user)
    birch = client_org(w.firm, "Birch Dental")
    make = task_service.create_task
    late = today - dt.timedelta(days=3)
    for title, org, who, due, status in (
        ("A", w.maple, w.sam_member, late, "todo"),  # overdue
        ("B", w.maple, w.sam_member, today, "doing"),  # due today: not overdue
        ("C", w.maple, w.sam_member, late, "waiting"),  # overdue
        ("D", w.maple, w.sam_member, late, "done"),  # done: not counted
        ("E", None, w.sam_member, None, "todo"),  # practice task
        ("F", birch, admin, late, "todo"),  # Sam can't see Birch
        ("G", w.maple, admin, None, "todo"),
    ):
        make(
            w.firm,
            title=title,
            organisation=org,
            assignee=who,
            due_date=due,
            status=status,
            user=w.admin_user,
        )


def test_counts_equal_the_list(w: EngagementWorld) -> None:
    _make(w)
    rows = _workload(w.admin_user, w)
    sam, olivia, kim = rows["Sam Patel"], rows["Olivia Admin"], rows["Kim Lee"]
    assert (sam["open_tasks"], sam["overdue_tasks"]) == (4, 2)
    assert (olivia["open_tasks"], olivia["overdue_tasks"]) == (2, 1)
    assert (kim["open_tasks"], kim["overdue_tasks"]) == (0, 0)
    assert sam["tasks_href"] == (
        f"/p/{w.firm.public_id}/tasks?staff={w.sam.public_id}&view=list&open=yes"
    )
    for name, person in (("Sam Patel", w.sam), ("Olivia Admin", w.admin_user), ("Kim Lee", w.kim)):
        listed = _list(w.admin_user, w, person.public_id)
        assert (rows[name]["open_tasks"], rows[name]["overdue_tasks"]) == (
            listed["count"],
            listed["overdue"],
        )
    # Sam as the viewer: the admin's Birch task isn't his to see, nor counted
    mine = _workload(w.sam, w)
    assert mine["Olivia Admin"]["open_tasks"] == 1
    assert _list(w.sam, w, w.admin_user.public_id)["count"] == 1


def test_overdue_uses_the_organisations_time_zone(w: EngagementWorld) -> None:
    w.maple.time_zone = "Pacific/Kiritimati"  # UTC+14: already tomorrow there
    w.maple.save()
    today_utc = timezone.now().date()
    task_service.create_task(
        w.firm,
        title="Due today in UTC",
        organisation=w.maple,
        assignee=w.sam_member,
        due_date=today_utc,
        user=w.admin_user,
    )
    rows = _workload(w.admin_user, w)
    listed = _list(w.admin_user, w, w.sam.public_id)
    assert rows["Sam Patel"]["overdue_tasks"] == listed["overdue"]
