"""O-06-T05 — auto-complete rule on source completion (per-practice setting).

Acceptance: a deadline paid → its linked task is done when the rule is on (and stays open when it
is off). Also: the G-09 paid hook (update() path), an engagement completed, a request whose
uploads are all reviewed; a new upload reopens a done review task.
"""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest

from numo9.audit.models import AuditEvent
from numo9.practice import catalogue, docrequests, task_generators, task_rules
from numo9.practice.models import TaskSource
from numo9.practice.settings import settings_for
from numo9.practice.states import transition
from numo9.taxpayments.downstream import PAID_HOOKS
from numo9.tenancy.context import org_context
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


def _rule(w: EngagementWorld, on: bool) -> None:
    row = settings_for(w.firm)
    row.tasks_autocomplete = on
    row.save()


def _pay(row: object) -> None:
    with org_context(row.organisation):  # type: ignore[attr-defined]
        row.status = "paid"  # type: ignore[attr-defined]
        row.save()  # type: ignore[attr-defined]


def test_deadline_paid_completes_the_linked_task_when_the_rule_is_on(w: EngagementWorld) -> None:
    assert settings_for(w.firm).tasks_autocomplete is True  # default on
    on = deadline(w.maple, D(2026, 12, 15), type="gst_hst_payment", label="GST/HST payment Q3")
    task_generators.from_deadlines(w.firm, TODAY)
    [task] = tasks(w)
    _pay(on)
    task.refresh_from_db()
    assert task.status == "done" and task.completed_at is not None
    with org_context(w.maple):
        event = AuditEvent.objects.get(action="practice.task.auto_completed")
    assert event.meta["source_id"] == str(on.public_id)
    # rule off: the next deadline's task stays open
    _rule(w, False)
    off = deadline(w.maple, D(2026, 12, 16), type="qst_payment", label="QST payment Q3")
    task_generators.from_deadlines(w.firm, TODAY)
    _pay(off)
    [kept] = tasks(w, source_id=str(off.public_id))
    assert kept.status == "todo"


def test_g09_paid_hook_completes_the_task(w: EngagementWorld) -> None:
    assert task_rules.on_obligation_paid in PAID_HOOKS
    row = deadline(w.maple, D(2026, 12, 15), type="gst_hst_payment")
    task_generators.from_deadlines(w.firm, TODAY)
    obligation = SimpleNamespace(organisation=w.maple)
    task_rules.on_obligation_paid(obligation, {"deadline": {"natural_key": row.natural_key}})
    assert [t.status for t in tasks(w)] == ["done"]
    task_rules.on_obligation_paid(obligation, {})  # no key: nothing
    task_rules.on_obligation_paid(obligation, {"deadline": {"natural_key": "unknown"}})


def test_engagement_completed_completes_its_deliverable_tasks(w: EngagementWorld) -> None:
    engagement = engaged(w)
    [task] = tasks(w, source_type=TaskSource.ENGAGEMENT)
    other = engaged(w)  # another engagement's task stays open
    for status in ("in_progress", "in_review"):
        transition(engagement, status, user=w.sam)
    assert tasks(w, pk=task.pk)[0].status == "todo"
    transition(engagement, "completed", user=w.sam)
    assert tasks(w, pk=task.pk)[0].status == "done"
    assert [t.status for t in tasks(w, source_id__contains=str(other.public_id))] == ["todo"]


def test_review_task_completes_when_uploads_are_reviewed_and_reopens_on_a_new_upload(
    w: EngagementWorld,
) -> None:
    request = sent(w)
    t4, bank, assets = items(request)
    uploaded(w, t4)
    uploaded(w, bank, "bank.pdf")
    [task] = tasks(w, source_type=TaskSource.DOCUMENT_REQUEST)
    docrequests.accept(t4, user=w.sam)
    assert tasks(w)[0].status == "todo"  # bank still waits for review
    docrequests.reject(bank, user=w.sam, comment="Page 2 missing")
    assert tasks(w)[0].status == "done"
    uploaded(w, bank, "bank-v2.pdf")  # a new file: the task is reopened
    assert tasks(w)[0].status == "todo" and len(tasks(w)) == 1
    docrequests.accept(bank, user=w.sam)  # required items reviewed → request completed too
    request.refresh_from_db()
    assert request.status == "completed"
    assert tasks(w)[0].status == "done"


def test_cancelled_request_completes_its_review_task(w: EngagementWorld) -> None:
    request = sent(w)
    uploaded(w, items(request)[0])
    docrequests.cancel(request, user=w.sam, reason="Client left")
    assert [t.status for t in tasks(w)] == ["done"]
