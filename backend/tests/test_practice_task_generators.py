"""O-06-T04 — task generators: engagement deliverables (O-02-T08 event), deadlines due within
the practice's lead time (O-04), document requests with uploads to review (O-03).

Acceptance: one task per source; a re-run makes 0 new tasks.
"""

from __future__ import annotations

import datetime as dt

import pytest

from numo9.practice import catalogue, events, task_generators
from numo9.practice.models import TaskSource
from numo9.practice.settings import settings_for
from numo9.practice.tasks import task_generators_job
from tests.practice_helpers import EngagementWorld
from tests.request_helpers import items, sent, uploaded
from tests.task_helpers import deadline, engaged, tasks

pytestmark = pytest.mark.django_db
D = dt.date
TODAY = D(2026, 12, 7)


@pytest.fixture
def w(monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: D(2026, 12, 1))
    return EngagementWorld()


def test_engagement_deliverables_become_tasks_once(w: EngagementWorld) -> None:
    assert task_generators.on_engaged in events.ENGAGED_HOOKS
    catalogue.update_service(
        w.bookkeeping,
        deliverables=[
            {"key": "statements", "label": "Bank statements", "kind": "document"},
            {"key": "reconcile", "label": "Reconcile", "kind": "task", "due_offset_days": 10},
            {"key": "sign_off", "label": "Partner sign-off", "kind": "review"},
        ],
    )
    engagement = engaged(w)
    rows = tasks(w, source_type=TaskSource.ENGAGEMENT)
    assert [(t.title, t.due_date, t.assignee, t.organisation) for t in rows] == [
        ("Reconcile", D(2026, 12, 11), w.sam_member, w.maple),
        ("Partner sign-off", D(2027, 1, 20), w.sam_member, w.maple),  # no offset → engagement due
    ]
    assert (
        rows[0].source_id
        == f"engagement:{engagement.public_id}:{w.bookkeeping.public_id}:reconcile"
    )
    assert rows[0].source_label == f"{engagement.number} — Reconcile"
    # the event replayed and the daily re-run: nothing new
    payload = {"deliverables": events.deliverables_payload(engagement)}
    task_generators.on_engaged(engagement, payload)
    assert task_generators.from_engagements(w.firm) == {"created": 0, "existing": 2}
    assert len(tasks(w)) == 2


def test_engagement_owner_is_the_assignee_when_they_have_access(w: EngagementWorld) -> None:
    admin = w.firm.members.get(user=w.admin_user)
    engaged(w, owner=admin)
    assert {t.assignee for t in tasks(w)} == {admin}


def test_deadlines_due_within_the_lead_time(w: EngagementWorld) -> None:
    soon = deadline(w.maple, D(2026, 12, 15), label="GST/HST return Jul–Sep 2026")
    deadline(w.maple, D(2026, 12, 21), label="QST return", type="qst_return")  # day 14: in
    deadline(w.maple, D(2026, 12, 22), label="Too far", type="t2")  # day 15: out
    deadline(w.maple, D(2026, 12, 10), label="Paid", type="gst_hst_payment", status="paid")
    deadline(w.maple, D(2026, 12, 1), label="Past", type="corp_instalment")  # before today
    deadline(w.maple, D(2026, 12, 9), label="Engagement", type="engagement")
    deadline(w.erable, D(2026, 12, 9), label="Érable GST/HST")  # served, no staff
    assert task_generators.from_deadlines(w.firm, TODAY) == {"created": 3, "existing": 0}
    rows = tasks(w, source_type=TaskSource.DEADLINE)
    assert [(t.title, t.assignee, t.priority) for t in rows] == [
        ("Érable GST/HST", None, "high"),
        ("GST/HST return Jul–Sep 2026", w.sam_member, "high"),
        ("QST return", w.sam_member, "high"),
    ]
    assert rows[1].source_id == str(soon.public_id) and rows[1].due_date == D(2026, 12, 15)
    assert task_generators.from_deadlines(w.firm, TODAY) == {"created": 0, "existing": 3}
    # a longer lead time reaches further; a shorter one never removes tasks
    row = settings_for(w.firm)
    row.task_deadline_lead_days = 30
    row.save()
    assert task_generators.from_deadlines(w.firm, TODAY)["created"] == 1


def test_document_request_with_uploads_needs_review(w: EngagementWorld) -> None:
    request = sent(w)
    assert task_generators.from_request(request) is None  # nothing uploaded yet
    t4, bank, _assets = items(request)
    uploaded(w, t4)  # the item's post_save makes the task at once
    [task] = tasks(w, source_type=TaskSource.DOCUMENT_REQUEST)
    assert task.title == f"Review uploads — {request.number}"
    assert (task.source_id, task.assignee, task.due_date) == (
        str(request.public_id),
        w.sam_member,
        request.due_date,
    )
    uploaded(w, bank, "bank.pdf")  # a second upload: still one task
    assert task_generators.from_requests(w.firm) == {"created": 0, "existing": 1}
    assert len(tasks(w)) == 1


def test_toggles_and_the_daily_job(w: EngagementWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    from django.utils import timezone

    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)
    row = settings_for(w.firm)
    row.tasks_from_engagements = row.tasks_from_deadlines = row.tasks_from_requests = False
    row.save()
    engaged(w)
    deadline(w.maple, D(2026, 12, 15))
    request = sent(w)
    uploaded(w, items(request)[0])
    assert task_generators.run(w.firm, TODAY) == {
        "engagements": {"created": 0, "existing": 0},
        "deadlines": {"created": 0, "existing": 0},
        "requests": {"created": 0, "existing": 0},
    }
    assert tasks(w) == []
    row.tasks_from_engagements = row.tasks_from_deadlines = row.tasks_from_requests = True
    row.save()
    first = task_generators.run_all(TODAY)
    assert first["created"] == 3  # Reconcile + the deadline + the review
    again = task_generators_job.run()
    assert again["created"] == 0 and again["existing"] >= 3
    assert len(tasks(w)) == 3


def test_daily_job_is_scheduled() -> None:
    from django.conf import settings

    from numo9.practice.tasks import TASKS_JOB

    assert settings.CELERY_BEAT_SCHEDULE[TASKS_JOB]["task"] == TASKS_JOB
