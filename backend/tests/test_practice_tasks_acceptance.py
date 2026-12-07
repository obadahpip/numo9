"""O-06-T13 — staff task board acceptance (deliverable): tasks filter by staff and organisation;
generated tasks never duplicate.

- Filters: a mixed set of manual and generated tasks over two clients, three staff and the
  practice itself; for every staff × organisation combination the API answers exactly the tasks
  computed from the rows (as the admin), and a staff member sees only what they may access.
- Generators: every source (engagement deliverables through the engaged event, deadlines due
  within the lead time, a request with uploads to review) run three times, the event replayed and
  the daily job run twice — one task per source, the database's unique constraint never hit.
"""

from __future__ import annotations

import datetime as dt
import itertools
from typing import Any

import pytest
from django.test import Client

from numo9.practice import catalogue, events, task_generators, task_service
from numo9.practice.models import PracticeTask, TaskSource
from numo9.practice.tasks import task_generators_job
from tests.practice_helpers import EngagementWorld
from tests.request_helpers import items, sent, uploaded
from tests.task_helpers import deadline, engaged
from tests.workspace_helpers import client_org

pytestmark = pytest.mark.django_db
D = dt.date
TODAY = D(2026, 12, 7)


@pytest.fixture
def w(monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    from django.utils import timezone

    monkeypatch.setattr(catalogue, "today", lambda: D(2026, 12, 1))
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)
    return EngagementWorld()


def _titles(browser: Client, w: EngagementWorld, **params: Any) -> list[str]:
    query = "&".join(f"{k}={v}" for k, v in params.items())
    answer = browser.get(f"/api/v1/practice/tasks?practice={w.firm.public_id}&done=all&{query}")
    assert answer.status_code == 200, answer.content
    return sorted(t["title"] for t in answer.json()["tasks"])


def test_tasks_filter_by_staff_and_organisation(w: EngagementWorld) -> None:
    admin_member = w.firm.members.get(user=w.admin_user)
    birch = client_org(w.firm, "Birch Dental", staff=[w.kim_member])
    engaged(w)  # generated: "Reconcile" for Sam at Maple & Pine
    deadline(birch, D(2026, 12, 15), label="Birch GST/HST")  # generated: Kim at Birch
    task_generators.from_deadlines(w.firm, TODAY)
    people = {"sam": w.sam_member, "kim": w.kim_member, "olivia": admin_member, "nobody": None}
    orgs = {"maple": w.maple, "birch": birch, "practice": None}
    for (who, member), (where, org) in itertools.product(people.items(), orgs.items()):
        if org is not None and member is not None and member is w.sam_member and org is birch:
            continue  # Sam can't be assigned at Birch
        if org is not None and member is w.kim_member and org is w.maple:
            continue  # nor Kim at Maple & Pine
        task_service.create_task(
            w.firm,
            title=f"{who}@{where}",
            organisation=org,
            assignee=member,
            user=w.admin_user,
            status="done" if who == "olivia" and where == "maple" else "todo",
        )
    rows = list(PracticeTask.objects.for_practice(w.firm).select_related("assignee__user"))
    assert len(rows) == 12  # 10 manual + 2 generated
    admin = Client()
    admin.force_login(w.admin_user)
    staff_values = {
        "sam": w.sam.public_id,
        "kim": w.kim.public_id,
        "olivia": w.admin_user.public_id,
        "nobody": "unassigned",
    }
    for (who, member), (where, org) in itertools.product(people.items(), orgs.items()):
        if org is None:
            continue  # the organisation filter names a client
        expected = sorted(
            r.title for r in rows if r.assignee == member and r.organisation_id == org.pk
        )
        got = _titles(admin, w, staff=staff_values[who], organisation=org.public_id)
        assert got == expected, (who, where)
    # staff alone, organisation alone
    assert _titles(admin, w, staff=w.sam.public_id) == sorted(
        ["Reconcile", "sam@maple", "sam@practice"]
    )
    assert _titles(admin, w, organisation=birch.public_id) == sorted(
        ["Birch GST/HST", "kim@birch", "nobody@birch", "olivia@birch"]
    )
    # Sam's own view: Maple & Pine and the practice's tasks, never Birch
    sam = Client()
    sam.force_login(w.sam)
    seen = _titles(sam, w)
    assert not [t for t in seen if "birch" in t.lower()]
    assert _titles(sam, w, organisation=birch.public_id) == []
    assert _titles(sam, w, staff=w.kim.public_id) == ["kim@practice"]


def test_generated_tasks_never_duplicate(w: EngagementWorld) -> None:
    engagement = engaged(w)
    deadline(w.maple, D(2026, 12, 15))
    request = sent(w)
    uploaded(w, items(request)[0])
    for _ in range(3):
        task_generators.from_deadlines(w.firm, TODAY)
        task_generators.from_requests(w.firm)
        task_generators.from_engagements(w.firm)
        task_generators.on_engaged(
            engagement, {"deliverables": events.deliverables_payload(engagement)}
        )
    first = task_generators_job.run()
    second = task_generators_job.run()
    assert first["created"] == second["created"] == 0
    rows = PracticeTask.objects.for_practice(w.firm)
    by_source = sorted((r.source_type, r.source_id) for r in rows)
    assert len(by_source) == len(set(by_source)) == 3
    assert {s for s, _ in by_source} == {
        TaskSource.ENGAGEMENT,
        TaskSource.DEADLINE,
        TaskSource.DOCUMENT_REQUEST,
    }
    # a deleted generated task isn't made again either
    gone = rows.get(source_type=TaskSource.DEADLINE)
    gone.soft_delete()
    task_generators.from_deadlines(w.firm, TODAY)
    assert PracticeTask.objects.for_practice(w.firm).count() == 3
