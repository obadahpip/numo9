"""O-06-T07 — API /api/v1/practice/tasks (+ bulk reassign) with filters staff / organisation /
group / status / due.

Acceptance: the filters answer the right tasks; the practice sweep passes (another practice's ids
→ 404). Also: visibility follows the A-01 resolver; create / patch (move, assign with the access
check) / delete; the assignee picker; bulk reassign preview and confirm; OpenAPI.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
import yaml
from django.test import Client
from django.utils import timezone

from numo9.practice import task_service
from numo9.practice.models import PracticeTask
from numo9.tenancy.models import PracticeAssignment, PracticeRole
from numo9.workspace.groups import add_organisation, create_group
from tests.practice_helpers import EngagementWorld
from tests.practice_sweep import sweep
from tests.workspace_helpers import client_org, member, practice, user

pytestmark = pytest.mark.django_db
URL = "/api/v1/practice/tasks"
D = dt.date


@pytest.fixture
def w() -> EngagementWorld:
    return EngagementWorld()


def _browser(person: Any) -> Client:
    browser = Client()
    browser.force_login(person)
    return browser


def _list(browser: Client, w: EngagementWorld, **params: Any) -> Any:
    query = "&".join(
        f"{k}={x}" for k, v in params.items() for x in (v if isinstance(v, list) else [v])
    )
    answer = browser.get(f"{URL}?practice={w.firm.public_id}&{query}")
    assert answer.status_code == 200, answer.content
    return answer.json()


def _titles(body: Any) -> list[str]:
    return [t["title"] for t in body["tasks"]]


def _world(w: EngagementWorld) -> dict[str, Any]:
    today = timezone.localdate()
    admin = w.firm.members.get(user=w.admin_user)
    birch = client_org(w.firm, "Birch Dental")  # not Sam's
    group = create_group(w.firm, "Retail")
    sub = group.add_child(practice=w.firm, name="Hardware")
    add_organisation(sub, w.maple)
    make = task_service.create_task
    return {
        "admin": admin,
        "birch": birch,
        "group": group,
        "late": make(
            w.firm,
            title="Late GST",
            organisation=w.maple,
            assignee=w.sam_member,
            user=w.admin_user,
            due_date=today - dt.timedelta(days=2),
        ),
        "today": make(
            w.firm,
            title="Today recon",
            organisation=w.maple,
            assignee=w.sam_member,
            user=w.admin_user,
            due_date=today,
            status="doing",
        ),
        "week": make(
            w.firm,
            title="Birch payroll",
            organisation=birch,
            assignee=admin,
            user=w.admin_user,
            due_date=today + dt.timedelta(days=5),
        ),
        "nodate": make(w.firm, title="Newsletter", user=w.admin_user, status="waiting"),
        "done": make(
            w.firm, title="Filed QST", organisation=w.maple, user=w.admin_user, status="done"
        ),
    }


def test_filters_by_staff_organisation_group_status_due(w: EngagementWorld) -> None:
    world = _world(w)
    admin = _browser(w.admin_user)
    everything = _list(admin, w)
    assert _titles(everything) == [
        "Late GST",
        "Today recon",
        "Birch payroll",
        "Newsletter",
        "Filed QST",
    ]
    assert everything["counts"] == {"todo": 2, "doing": 1, "waiting": 1, "done": 1}
    assert everything["overdue"] == 1
    late = everything["tasks"][0]
    assert late["overdue"] and late["assignee"]["name"] == "Sam Patel"
    assert late["organisation"]["name"] == "Maple & Pine Supply Co."
    assert late["source"] == {
        "type": "manual",
        "id": "",
        "label": "",
        "href": None,
        "exists": True,
    }
    # staff
    assert _titles(_list(_browser(w.sam), w, staff="me")) == ["Late GST", "Today recon"]
    assert _titles(_list(admin, w, staff=w.sam.public_id)) == ["Late GST", "Today recon"]
    assert _titles(_list(admin, w, staff="unassigned")) == ["Newsletter", "Filed QST"]
    assert (
        admin.get(f"{URL}?practice={w.firm.public_id}&staff={w.ana.public_id}").status_code == 404
    )
    # organisation, group (with sub-groups)
    assert _titles(_list(admin, w, organisation=world["birch"].public_id)) == ["Birch payroll"]
    assert _titles(_list(admin, w, group=world["group"].public_id)) == [
        "Late GST",
        "Today recon",
        "Filed QST",
    ]
    # status (one and several), due
    assert _titles(_list(admin, w, status="waiting")) == ["Newsletter"]
    assert _titles(_list(admin, w, status=["todo", "doing"])) == [
        "Late GST",
        "Today recon",
        "Birch payroll",
    ]
    assert _titles(_list(admin, w, due="overdue")) == ["Late GST"]
    assert _titles(_list(admin, w, due="today")) == ["Today recon"]
    assert _titles(_list(admin, w, due="week")) == ["Today recon", "Birch payroll"]
    assert _titles(_list(admin, w, due="none")) == ["Newsletter", "Filed QST"]
    assert admin.get(f"{URL}?practice={w.firm.public_id}&due=soon").status_code == 400
    assert _titles(_list(admin, w, q="birch")) == ["Birch payroll"]
    # combined: Sam's overdue tasks at Maple & Pine
    assert _titles(
        _list(admin, w, staff=w.sam.public_id, organisation=w.maple.public_id, due="overdue")
    ) == ["Late GST"]
    # done long ago: hidden unless done=all / status=done
    PracticeTask.objects.for_practice(w.firm).filter(pk=world["done"].pk).update(
        completed_at=timezone.now() - dt.timedelta(days=40)
    )
    assert "Filed QST" not in _titles(_list(admin, w))
    assert "Filed QST" in _titles(_list(admin, w, done="all"))
    assert _titles(_list(admin, w, status="done")) == ["Filed QST"]


def test_visibility_follows_access(w: EngagementWorld) -> None:
    world = _world(w)
    sam = _browser(w.sam)
    # Sam: Maple & Pine and the practice task; not Birch
    assert _titles(_list(sam, w)) == ["Late GST", "Today recon", "Newsletter", "Filed QST"]
    birch_task = world["week"].public_id
    assert sam.get(f"{URL}/{birch_task}?practice={w.firm.public_id}").status_code == 404
    # Kim (unassigned) sees only the practice task
    assert _titles(_list(_browser(w.kim), w)) == ["Newsletter"]
    # the owner of a client (not a member) gets nothing
    assert _browser(w.ana).get(f"{URL}?practice={w.firm.public_id}").status_code == 404
    # revoked on the next request
    PracticeAssignment.objects.filter(practice=w.firm, organisation=w.maple).update(active=False)
    assert _titles(_list(sam, w)) == ["Newsletter"]


def test_create_patch_delete(w: EngagementWorld) -> None:
    sam = _browser(w.sam)
    created = sam.post(
        URL,
        {
            "practice": str(w.firm.public_id),
            "title": "Year-end binder",
            "organisation": str(w.maple.public_id),
            "assignee": str(w.sam.public_id),
            "due_date": "2026-12-11",
            "checklist": [{"label": "Trial balance", "done": False}],
        },
        content_type="application/json",
    )
    assert created.status_code == 201, created.content
    body = created.json()
    assert (body["assignee"]["id"], body["due_date"], body["progress"]) == (
        str(w.sam.public_id),
        "2026-12-11",
        {"done": 0, "total": 1},
    )
    url = f"{URL}/{body['id']}?practice={w.firm.public_id}"
    # quick-add (O-06-T09): assign_to_me puts it in the creator's "My tasks"
    mine = sam.post(
        URL,
        {"practice": str(w.firm.public_id), "title": "Call Ana", "assign_to_me": True},
        content_type="application/json",
    ).json()
    assert mine["assignee"]["id"] == str(w.sam.public_id) and mine["organisation"] is None
    # not served / no access
    refused = sam.post(
        URL,
        {"practice": str(w.firm.public_id), "title": "x", "organisation": str(w.erable.public_id)},
        content_type="application/json",
    )
    assert refused.json()["code"] == "practice.task.not_served"
    no_access = sam.patch(url, {"assignee": str(w.kim.public_id)}, content_type="application/json")
    assert no_access.status_code == 400
    assert no_access.json()["code"] == "practice.task.assignee_no_access"
    # move, edit, checklist, unassign
    moved = sam.patch(
        url,
        {
            "status": "doing",
            "title": "Year-end binder 2026",
            "checklist": [{"label": "Trial balance", "done": True}],
            "assignee": None,
        },
        content_type="application/json",
    ).json()
    assert (moved["status"], moved["title"], moved["progress"], moved["assignee"]) == (
        "doing",
        "Year-end binder 2026",
        {"done": 1, "total": 1},
        None,
    )
    done = sam.patch(url, {"status": "done"}, content_type="application/json").json()
    assert done["completed_at"] is not None
    bad = sam.patch(url, {"checklist": [{"label": ""}]}, content_type="application/json")
    assert bad.json()["code"] == "practice.task.checklist"
    # a reviewer reads but can't change; a read-only member reads
    reviewer = user("rev@lakeview.ca", "Rae Reviewer")
    member(w.firm, reviewer, PracticeRole.REVIEWER)
    PracticeAssignment.objects.get(practice=w.firm, organisation=w.maple).assigned_staff.add(
        w.firm.members.get(user=reviewer)
    )
    assert _browser(reviewer).get(url).status_code == 200
    assert (
        _browser(reviewer)
        .patch(url, {"status": "todo"}, content_type="application/json")
        .status_code
        == 403
    )
    assert sam.delete(url).status_code == 204
    assert sam.get(url).status_code == 404


def test_assignee_picker(w: EngagementWorld) -> None:
    admin = _browser(w.admin_user)
    base = f"{URL}/assignees?practice={w.firm.public_id}"

    def names(body: Any) -> list[str]:
        return [a["name"] for a in body["assignees"]]

    assert names(admin.get(f"{base}&organisation={w.maple.public_id}").json()) == [
        "Olivia Admin",
        "Sam Patel",
    ]
    assert names(admin.get(base).json()) == ["Kim Lee", "Olivia Admin", "Sam Patel"]
    assert _browser(w.kim).get(f"{base}&organisation={w.maple.public_id}").status_code == 404
    # quick-add's client picker (O-06-T09): the clients Sam works on, with time zones
    clients = _browser(w.sam).get(f"{URL}/clients?practice={w.firm.public_id}").json()["clients"]
    assert [(c["name"], c["time_zone"]) for c in clients] == [
        ("Maple & Pine Supply Co.", w.maple.time_zone or "America/Toronto")
    ]


def test_bulk_reassign_preview_then_confirm(w: EngagementWorld) -> None:
    world = _world(w)
    admin = _browser(w.admin_user)
    ids = [str(world[k].public_id) for k in ("late", "today", "week", "done")]
    ids.append("00000000-0000-4000-8000-000000000000")
    body = {"practice": str(w.firm.public_id), "tasks": ids, "assignee": str(w.sam.public_id)}
    preview = admin.post(f"{URL}/bulk-reassign", body, content_type="application/json").json()
    assert preview["confirmed"] is False
    assert [(line["title"], line["outcome"], line.get("reason")) for line in preview["lines"]] == [
        ("Late GST", "no_change", None),
        ("Today recon", "no_change", None),
        ("Birch payroll", "skipped", "no_access"),  # Sam can't access Birch Dental
        ("Filed QST", "skipped", "done"),
        ("", "skipped", "not_found"),
    ]
    assert PracticeTask.objects.for_practice(w.firm).filter(assignee=w.sam_member).count() == 2
    body["assignee"] = str(w.admin_user.public_id)
    result = admin.post(
        f"{URL}/bulk-reassign", {**body, "confirm": True}, content_type="application/json"
    ).json()
    assert result["totals"] == {"changed": 2, "unchanged": 1, "skipped": 2}
    assert [line["outcome"] for line in result["lines"]] == [
        "changed",
        "changed",
        "unchanged",  # Birch payroll was already the admin's
        "skipped",
        "skipped",
    ]
    assert result["lines"][0]["before"]["name"] == "Sam Patel"
    assert result["lines"][0]["after"]["name"] == "Olivia Admin"
    assert PracticeTask.objects.for_practice(w.firm).filter(assignee=world["admin"]).count() == 3
    # an accountant can't bulk-reassign
    denied = _browser(w.sam).post(f"{URL}/bulk-reassign", body, content_type="application/json")
    assert denied.status_code == 403


def test_practice_sweep_and_openapi(w: EngagementWorld) -> None:
    mine = task_service.create_task(w.firm, title="Mine", user=w.admin_user)
    rival_admin = user("admin@rival.ca", "Rival Admin")
    rival = practice("Rival LLP", rival_admin)
    theirs = task_service.create_task(rival, title="Theirs", user=rival_admin)
    problems = sweep(
        _browser(w.admin_user),
        str(w.firm.public_id),
        str(rival.public_id),
        {"task_id": (mine.public_id, theirs.public_id)},
    )
    assert [p for p in problems if "practice/tasks" in p] == []
    paths = yaml.safe_load(_browser(w.sam).get("/api/schema/").content)["paths"]
    assert set(paths["/api/v1/practice/tasks"]) >= {"get", "post"}
    assert set(paths["/api/v1/practice/tasks/{task_id}"]) >= {"get", "patch", "delete"}
    assert "post" in paths["/api/v1/practice/tasks/bulk-reassign"]
    assert "get" in paths["/api/v1/practice/tasks/assignees"]
    assert "get" in paths["/api/v1/practice/tasks/clients"]
