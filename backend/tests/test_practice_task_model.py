"""O-06-T02 — PracticeTask (practice 0014).

Acceptance: the migration applies cleanly. Also: a task belongs to a practice and optionally an
organisation; the database refuses an unknown status / priority / source, a manual task with a
source id or a generated one without, two tasks of one source, ``done`` without ``completed_at``
(and the reverse) and an empty title; the checklist is validated (``practice.task.checklist``).
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from numo9.practice.models import PracticeTask, TaskSource, TaskStatus, validate_checklist
from numo9.tenancy.context import practice_context
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


@pytest.fixture
def w() -> EngagementWorld:
    return EngagementWorld()


def _task(w: EngagementWorld, **fields: Any) -> PracticeTask:
    row = PracticeTask(**{"practice": w.firm, "title": "Reconcile November", **fields})
    row.save()
    return row


def _refused(make: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make()


def test_migration_creates_the_table_and_constraints() -> None:
    assert "practice_practicetask" in connection.introspection.table_names()
    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor, "practice_practicetask")
    for name in (
        "practice_task_one_per_source",
        "practice_task_status_valid",
        "practice_task_source_id",
        "practice_task_completed_at",
        "practice_task_assignee_idx",
        "practice_task_due_idx",
    ):
        assert name in constraints


def test_task_defaults_and_optional_organisation(w: EngagementWorld) -> None:
    own = _task(w, title="Practice newsletter")
    assert (own.status, own.priority, own.source_type, own.checklist) == (
        "todo",
        "normal",
        "manual",
        [],
    )
    assert own.organisation is None and own.is_open
    client = _task(w, organisation=w.maple, assignee=w.sam_member, title="Q3 GST/HST")
    with practice_context(w.firm):
        assert list(PracticeTask.objects.filter(organisation=w.maple)) == [client]


def test_database_refusals(w: EngagementWorld) -> None:
    _refused(lambda: _task(w, status="later"))
    _refused(lambda: _task(w, priority="asap"))
    _refused(lambda: _task(w, source_type="email", source_id="x"))
    _refused(lambda: _task(w, source_id="deadline-1"))  # manual with a source id
    _refused(lambda: _task(w, source_type=TaskSource.DEADLINE))  # generated without one
    _refused(lambda: _task(w, status=TaskStatus.DONE))  # done without completed_at
    _refused(lambda: _task(w, completed_at=timezone.now()))  # completed_at while open
    _refused(lambda: _task(w, title=""))
    _task(w, source_type=TaskSource.DEADLINE, source_id="d-1", source_label="GST/HST Q3")
    _refused(lambda: _task(w, source_type=TaskSource.DEADLINE, source_id="d-1"))
    # the same id from another kind of source is another source
    _task(w, source_type=TaskSource.DOCUMENT_REQUEST, source_id="d-1")
    _task(w, status=TaskStatus.DONE, completed_at=timezone.now())


def test_checklist_validation(w: EngagementWorld) -> None:
    assert validate_checklist([{"label": "  Import   lines ", "done": True}]) == [
        {"label": "Import lines", "done": True}
    ]
    assert validate_checklist(None) == []
    for bad in (
        "list",
        [{"label": ""}],
        [{"label": "x", "done": "yes"}],
        [{"label": "x", "extra": 1}],
        [{"label": "x" * 201}],
        [{"label": "x"}] * 51,
    ):
        with pytest.raises(ValidationError) as caught:
            validate_checklist(bad)
        assert caught.value.code == "practice.task.checklist"
    row = PracticeTask(practice=w.firm, title=" ", checklist=[{"label": ""}])
    with pytest.raises(ValidationError) as caught, practice_context(w.firm):
        row.full_clean(exclude=["practice", "created_by"])
    assert set(caught.value.message_dict) == {"title", "checklist"}
