"""O-03-T08 — the daily reminder job: 10 / 5 / 2 days before and 2 / 5 / 10 days after the due
date, once per step; stop rules; idempotent.

Acceptance ("time machine": the job is run on every day of a request's life, twice a day): one
reminder per step, none after completion. Also: a job that missed days sends the latest step only;
nothing for a cancelled request, a request with nothing left for the client, or steps before it
was sent; a new due date starts a new cycle; the beat schedule and the task are registered.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.conf import settings as django_settings
from django.utils import timezone
from freezegun import freeze_time

from numo9.notifications.models import EmailMessage
from numo9.practice import docrequests, tasks
from numo9.practice.docrequests import ItemInput
from numo9.practice.models import DocumentRequest, DocumentRequestReminder
from numo9.practice.reminders import send_due_reminders
from tests.practice_helpers import EngagementWorld
from tests.request_helpers import items, sent, uploaded

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def w() -> EngagementWorld:
    return EngagementWorld()


def _request(w: EngagementWorld, due: dt.date, sent_on: dt.date, **fields: Any) -> DocumentRequest:
    request = sent(w, due_date=due, **fields)
    sent_at = timezone.make_aware(dt.datetime.combine(sent_on, dt.time(9)))
    DocumentRequest._base_manager.filter(pk=request.pk).update(sent_at=sent_at)
    request.refresh_from_db()
    return request


def _days(start: dt.date, end: dt.date) -> list[dt.date]:
    return [start + dt.timedelta(days=n) for n in range((end - start).days + 1)]


def _mail() -> list[EmailMessage]:
    return list(
        EmailMessage.platform_messages.filter(kind="practice.request.reminder").order_by("pk")
    )


def test_one_reminder_per_step_over_the_whole_life(w: EngagementWorld) -> None:
    request = _request(w, D(2027, 2, 15), D(2027, 1, 2))
    log: list[tuple[dt.date, Any]] = []
    for day in _days(D(2027, 1, 2), D(2027, 3, 10)):
        first = send_due_reminders(day)
        second = send_due_reminders(day)  # the same day again: nothing
        assert second["total"] == 0
        if first["total"]:
            log.append((day, first["sent"]))
    assert log == [
        (D(2027, 2, 5), {"before_10": 1}),
        (D(2027, 2, 10), {"before_5": 1}),
        (D(2027, 2, 13), {"before_2": 1}),
        (D(2027, 2, 17), {"after_2": 1}),
        (D(2027, 2, 20), {"after_5": 1}),
        (D(2027, 2, 25), {"after_10": 1}),
    ]
    rows = DocumentRequestReminder._base_manager.filter(request=request)
    assert rows.count() == 6
    mail = _mail()
    assert len(mail) == 6 and {m.to_email for m in mail} == {"ana@mapleandpine.ca"}
    assert mail[0].subject == (
        "Reminder: documents for Lakeview CPA due 2027-02-15 — Year-end 2026"
    )
    assert "in 10 days, by 2027-02-15" in mail[0].text_body and "- T4 slips" in mail[0].text_body
    assert mail[3].subject == "Overdue: documents for Lakeview CPA — Year-end 2026"
    assert "(2 days ago)" in mail[3].text_body


def test_no_reminder_after_completion_or_cancellation(w: EngagementWorld) -> None:
    done = _request(w, D(2027, 2, 15), D(2027, 1, 2))
    gone = _request(w, D(2027, 2, 15), D(2027, 1, 2), title="Gone")
    assert send_due_reminders(D(2027, 2, 5))["total"] == 2
    for item in items(done)[:2]:
        docrequests.mark_not_applicable(item, user=w.sam, reason="n/a", staff=True)
    done.refresh_from_db()
    assert done.status == "completed"
    docrequests.cancel(gone, user=w.sam, reason="Client left")
    sent_days = [d for d in _days(D(2027, 2, 6), D(2027, 3, 31)) if send_due_reminders(d)["total"]]
    assert sent_days == []
    assert len(_mail()) == 2


def test_nothing_left_for_the_client_stops_reminders(w: EngagementWorld) -> None:
    request = _request(w, D(2027, 2, 15), D(2027, 1, 2), items=[ItemInput("Bank")])
    [bank] = items(request)
    uploaded(w, bank, "bank.pdf")  # waiting for the accountant, not the client
    assert [d for d in _days(D(2027, 1, 2), D(2027, 3, 1)) if send_due_reminders(d)["total"]] == []
    docrequests.reject(bank, user=w.sam, comment="Page 2 missing")  # the client's turn again
    assert send_due_reminders(D(2027, 2, 20))["sent"] == {"after_5": 1}


def test_missed_days_send_the_latest_step_only_and_never_before_sending(
    w: EngagementWorld,
) -> None:
    late = _request(w, D(2027, 2, 15), D(2027, 1, 2))
    # The job didn't run between 1 February and the 14th: one reminder, the latest step.
    assert send_due_reminders(D(2027, 2, 14))["sent"] == {"before_2": 1}
    assert send_due_reminders(D(2027, 2, 15))["total"] == 0
    # Sent 3 days before the due date: the 10- and 5-day steps were before it was sent.
    docrequests.cancel(late, user=w.sam, reason="Moved to another request")
    fresh = _request(w, D(2027, 2, 15), D(2027, 2, 12), title="Fresh")
    assert send_due_reminders(D(2027, 2, 12))["total"] == 0
    assert send_due_reminders(D(2027, 2, 13))["sent"] == {"before_2": 1}
    steps = DocumentRequestReminder._base_manager.filter(request=fresh)
    assert list(steps.values_list("step", flat=True)) == ["before_2"]
    docrequests.cancel(fresh, user=w.sam, reason="Done by phone")
    DocumentRequest._base_manager.filter(pk=late.pk).update(status="sent")
    # A new due date starts a new cycle.
    DocumentRequest._base_manager.filter(pk=late.pk).update(due_date=D(2027, 3, 31))
    assert send_due_reminders(D(2027, 3, 21))["sent"] == {"before_10": 1}


def test_the_daily_job_is_scheduled_and_runs_on_todays_date(w: EngagementWorld) -> None:
    from celery import current_app

    entry = django_settings.CELERY_BEAT_SCHEDULE[tasks.REMINDERS_JOB]
    assert entry["task"] == tasks.REMINDERS_JOB and tasks.REMINDERS_JOB in current_app.tasks
    _request(w, D(2027, 2, 15), D(2027, 1, 2))
    with freeze_time("2027-02-05 14:00:00"):
        assert tasks.request_reminders_job.run() == {
            "date": "2027-02-05",
            "sent": {"before_10": 1},
            "total": 1,
        }
        assert tasks.request_reminders_job.run()["total"] == 0
