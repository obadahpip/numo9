"""M-04-T03 — WorkerChecklist instantiation on hire / termination (Celery job from a signal).

Acceptance: a hire creates the checklist with due dates. Also: activation and rehire send the hire
signal, termination the offboarding one; the job (numo9.people.instantiate_checklist, idempotency
key per worker / kind / anchor date) creates the checklist once — a redelivered message or a
second start does nothing; items copy the template (later template edits don't change them);
no default template → nothing created; a worker imported already active is not a hire; item
actions (complete, skip with a note, reopen) by a user, required items can't be skipped, the
checklist completes when every required item is done; progress, overdue, scrubbed notes, audit,
forced RLS.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.exceptions import ValidationError

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.jobs.models import JobRun
from numo9.people import checklists, lifecycle
from numo9.people.checklist_models import (
    ChecklistTemplate,
    WorkerChecklist,
    WorkerChecklistItem,
)
from numo9.people.models import Worker
from numo9.people.tasks import instantiate_checklist
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.job_helpers import deliver
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
D = dt.date
JOB = "numo9.people.instantiate_checklist"


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def dana() -> User:
    return User.objects.create_user(
        email="dana@mapleandpine.ca", password="x" * 12, name="Dana Owen"
    )


def jobs(sent: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [m for m in sent if m["task"] == JOB]


def hire(org: Organisation, sent: list[dict[str, Any]], **fields: Any) -> tuple[Worker, Any]:
    row = worker(org, **fields)
    with org_context(org):
        lifecycle.activate(row)
    message = jobs(sent)[-1]
    return row, message


def test_hire_creates_the_onboarding_checklist_with_due_dates(
    org: Organisation, sent: list[dict[str, Any]]
) -> None:
    maya, message = hire(org, sent)
    assert message["kwargs"]["kind"] == "onboarding"
    assert message["kwargs"]["anchor"] == "2026-01-05"
    assert message["kwargs"]["worker"] == str(maya.public_id)
    result = deliver(instantiate_checklist, message)
    assert result["created"] is True and result["items"] == 10
    with org_context(org):
        checklist = WorkerChecklist.objects.get(worker=maya)
        assert (checklist.kind, checklist.anchor_date, checklist.name, checklist.status) == (
            "onboarding",
            D(2026, 1, 5),
            "Standard onboarding",
            "open",
        )
        due = {i.code: i.due_date for i in checklists.items(checklist)}
        assert due["offer_letter"] == D(2026, 1, 5)
        assert due["td1"] == D(2026, 1, 9)
        assert due["safety"] == D(2026, 1, 16)
        assert due["probation"] == D(2026, 4, 3)
        run = JobRun.objects.get(task_name=JOB)
        assert run.status == "succeeded"
        assert run.idempotency_key.endswith(f"{maya.public_id}:onboarding:2026-01-05")


def test_once_per_event(org: Organisation, sent: list[dict[str, Any]]) -> None:
    maya, message = hire(org, sent)
    deliver(instantiate_checklist, message)
    deliver(instantiate_checklist, message)  # redelivered: the finished run is not run again
    with org_context(org):
        checklists.on_hired(Worker, worker=maya, day=maya.hire_date)  # a second start
        assert JobRun.objects.filter(task_name=JOB).count() == 1
        assert (
            checklists.instantiate(maya, "onboarding", D(2026, 1, 5))
            == WorkerChecklist.objects.get()
        )
        assert WorkerChecklistItem.objects.count() == 10


def test_termination_and_rehire(org: Organisation, sent: list[dict[str, Any]]) -> None:
    maya, message = hire(org, sent)
    deliver(instantiate_checklist, message)
    with org_context(org):
        lifecycle.terminate(maya, D(2026, 6, 30), "Resigned")
    leaving = jobs(sent)[-1]
    assert (leaving["kwargs"]["kind"], leaving["kwargs"]["anchor"]) == ("offboarding", "2026-06-30")
    assert deliver(instantiate_checklist, leaving)["items"] == 9
    with org_context(org):
        lifecycle.rehire(maya, D(2026, 9, 1))
    back = jobs(sent)[-1]
    assert (back["kwargs"]["kind"], back["kwargs"]["anchor"]) == ("onboarding", "2026-09-01")
    deliver(instantiate_checklist, back)
    with org_context(org):
        rows = list(WorkerChecklist.objects.filter(worker=maya).order_by("anchor_date"))
        assert [(c.kind, c.anchor_date) for c in rows] == [
            ("onboarding", D(2026, 1, 5)),
            ("offboarding", D(2026, 6, 30)),
            ("onboarding", D(2026, 9, 1)),
        ]
        exit_interview = checklists.item_by_code(rows[1], "exit_interview")
        assert exit_interview.due_date == D(2026, 6, 27) and exit_interview.owner_role == "hr"


def test_template_edits_dont_change_checklists_and_no_default(
    org: Organisation, sent: list[dict[str, Any]]
) -> None:
    maya, message = hire(org, sent)
    deliver(instantiate_checklist, message)
    with org_context(org):
        template = ChecklistTemplate.objects.get(code="standard_onboarding")
        task = template.live_tasks().get(code="td1")
        task.title = "TD1 forms"
        task.due_offset_days = 1
        task.save()
        item = checklists.item_by_code(WorkerChecklist.objects.get(worker=maya), "td1")
        assert (item.title, item.due_date) == ("TD1 and provincial TD1 captured", D(2026, 1, 9))
        template.is_default = False
        template.save()
    gigi, second = hire(
        org, sent, legal_first_name="Grace", legal_last_name="Okafor", email="g@x.ca"
    )
    assert deliver(instantiate_checklist, second) == {
        "created": False,
        "reason": "no_default_template",
    }


def test_imported_active_worker_is_not_a_hire(
    org: Organisation, sent: list[dict[str, Any]]
) -> None:
    worker(org, status="active")
    assert jobs(sent) == []


def test_item_actions_progress_and_completion(
    org: Organisation, sent: list[dict[str, Any]], dana: User
) -> None:
    maya, message = hire(org, sent)
    deliver(instantiate_checklist, message)
    with org_context(org):
        checklist = WorkerChecklist.objects.get(worker=maya)
        assert [i.code for i in checklists.overdue(checklist, today=D(2026, 1, 11))] == [
            "offer_letter",
            "sin_address",
            "td1",
            "direct_deposit",
            "first_week",
            "self_service",
        ]
        first_week = checklists.item_by_code(checklist, "first_week")
        with pytest.raises(ValidationError) as no_note:
            checklists.skip_item(first_week, dana, "  ")
        assert no_note.value.error_dict["note"][0].code == "people.checklist.note_required"
        checklists.skip_item(first_week, dana, "Remote start; plan by video")
        td1 = checklists.item_by_code(checklist, "td1")
        with pytest.raises(ValidationError) as required:
            checklists.skip_item(td1, dana, "later")
        assert required.value.error_dict["status"][0].code == "people.checklist.required_skip"
        with pytest.raises(ValidationError) as anonymous:
            checklists.complete_item(td1, None)
        assert (
            anonymous.value.error_dict["completed_by"][0].code == "people.checklist.user_required"
        )
        for code in ("offer_letter", "sin_address", "td1"):
            checklists.complete_item(checklists.item_by_code(checklist, code), dana)
        progress = checklists.progress(checklist)
        assert (progress.done, progress.skipped, progress.total, progress.required_open) == (
            3,
            1,
            10,
            1,
        )
        assert progress.percent == 30
        checklist.refresh_from_db()
        assert checklist.status == "open"
        safety = checklists.item_by_code(checklist, "safety")
        checklists.complete_item(safety, dana, note="Done with SIN 046 454 286 on file")
        checklist.refresh_from_db()
        assert checklist.status == "complete" and checklist.completed_at is not None
        safety.refresh_from_db()
        assert "046" not in safety.note and safety.completed_by == dana
        checklists.reopen_item(safety, dana)
        checklist.refresh_from_db()
        assert checklist.status == "open" and checklist.completed_at is None
        events = AuditEvent.objects.filter(action="people.workerchecklistitem.updated")
        assert events.count() >= 6
        assert "046 454 286" not in str(list(events.values_list("changes", flat=True)))
    for table in ("people_workerchecklist", "people_workerchecklistitem"):
        assert rls_flags(table) == (True, True)
