"""O-06-T10 — bulk reassign with preview and per-row result (V-03 pattern).

Acceptance: 50 tasks reassigned through the API with one result line per task. Also: the preview
writes nothing; a failure on one task is that task's line (failed) and never rolls back the
others; each change is audited; at most 500 tasks; an unknown assignee is refused.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.practice import task_service
from numo9.practice.models import PracticeTask
from numo9.tenancy.context import org_context
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db
URL = "/api/v1/practice/tasks/bulk-reassign"


@pytest.fixture
def w() -> EngagementWorld:
    return EngagementWorld()


def _post(browser: Client, body: dict[str, Any]) -> Any:
    return browser.post(URL, body, content_type="application/json")


def _fifty(w: EngagementWorld) -> list[PracticeTask]:
    return [
        task_service.create_task(
            w.firm,
            title=f"Task {n:02d}",
            organisation=w.maple,
            assignee=w.sam_member,
            user=w.admin_user,
        )
        for n in range(50)
    ]


def test_fifty_tasks_reassigned_with_a_result_per_task(w: EngagementWorld) -> None:
    rows = _fifty(w)
    admin = Client()
    admin.force_login(w.admin_user)
    body = {
        "practice": str(w.firm.public_id),
        "tasks": [str(t.public_id) for t in rows],
        "assignee": str(w.admin_user.public_id),
    }
    preview = _post(admin, body).json()
    assert preview["confirmed"] is False and preview["totals"] == {"change": 50}
    assert len(preview["lines"]) == 50
    assert PracticeTask.objects.for_practice(w.firm).filter(assignee=w.sam_member).count() == 50
    result = _post(admin, {**body, "confirm": True}).json()
    assert result["totals"] == {"changed": 50}
    assert [line["task"] for line in result["lines"]] == body["tasks"]  # selection order kept
    assert {line["outcome"] for line in result["lines"]} == {"changed"}
    admin_member = w.firm.members.get(user=w.admin_user)
    assert PracticeTask.objects.for_practice(w.firm).filter(assignee=admin_member).count() == 50
    with org_context(w.maple):
        assert AuditEvent.objects.filter(action="practice.task.bulk_reassigned").count() == 50
    # again: every line unchanged, nothing written
    again = _post(admin, {**body, "confirm": True}).json()
    assert again["totals"] == {"unchanged": 50}


def test_one_failure_is_its_own_line(w: EngagementWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    rows = _fifty(w)[:5]
    broken = rows[2]
    real = task_service.assign

    def assign(task: PracticeTask, member: Any, **kwargs: Any) -> PracticeTask:
        if task.pk == broken.pk:
            raise ValidationError({"assignee": [ValidationError("Locked", code="x")]})
        return real(task, member, **kwargs)

    monkeypatch.setattr(task_service, "assign", assign)
    admin = Client()
    admin.force_login(w.admin_user)
    result = _post(
        admin,
        {
            "practice": str(w.firm.public_id),
            "tasks": [str(t.public_id) for t in rows],
            "assignee": None,
            "confirm": True,
        },
    ).json()
    assert result["totals"] == {"changed": 4, "failed": 1}
    assert result["lines"][2]["outcome"] == "failed"
    assert result["lines"][2]["detail"]
    left = PracticeTask.objects.for_practice(w.firm).filter(pk__in=[t.pk for t in rows])
    assert sorted(t.pk for t in left if t.assignee_id is not None) == [broken.pk]


def test_limits_and_refusals(w: EngagementWorld) -> None:
    admin = Client()
    admin.force_login(w.admin_user)
    base = {"practice": str(w.firm.public_id), "assignee": None}
    too_many = [f"00000000-0000-4000-8000-{n:012d}" for n in range(501)]
    answer = _post(admin, {**base, "tasks": too_many})
    assert answer.status_code == 400 and answer.json()["code"] == "practice.task.bulk_max"
    answer = _post(admin, {**base, "tasks": too_many[:1], "assignee": str(w.ana.public_id)})
    assert answer.status_code == 400 and answer.json()["code"] == "practice.task.assignee"
    assert _post(admin, {**base, "tasks": []}).status_code == 400
