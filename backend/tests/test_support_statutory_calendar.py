"""T-05H-T31 — 12-month statutory calendar: January year change (CPP/CPP2/EI/QPP/QPIP, T4127
January edition, provincial rates), July T4127 edition, quarterly rate notices / CCA classes /
Bank of Canada FX source check; reminders through the A-08 job open one statutory-update ticket
per event when its preparation starts, once; the published page is in step with the code."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from numo9.jobs.runtime import start_job
from numo9.support.models import Kind, SupportRequest
from numo9.support.statutory_calendar import (
    calendar,
    create_reminders,
    due_reminders,
    render_markdown,
)
from numo9.support.tasks import statutory_reminders_job
from numo9.support.tracker import memory_tracker
from tests.support_helpers import reset_tracker

PAGE = Path(__file__).resolve().parents[2] / "docs" / "runbook" / "statutory-calendar.md"


def test_twelve_months_of_events() -> None:
    events = calendar(dt.date(2027, 1, 1))
    assert [(e.effective.isoformat(), e.kind) for e in events] == [
        ("2027-01-01", "year_change"),
        ("2027-01-01", "quarterly"),
        ("2027-04-01", "quarterly"),
        ("2027-07-01", "t4127_july"),
        ("2027-07-01", "quarterly"),
        ("2027-10-01", "quarterly"),
    ]
    year = events[0]
    text = " ".join(year.items)
    for word in ("CPP2", "EI", "QPP", "QPIP", "T4127 January edition", "Provincial"):
        assert word in text
    assert year.prepare_on == dt.date(2026, 11, 1)
    quarterly = " ".join(events[1].items)
    assert "CCA class" in quarterly and "Bank of Canada FX" in quarterly
    assert "rate notices" in quarterly
    assert events[3].prepare_on == dt.date(2027, 5, 1)
    # Starting mid-month: only the events still ahead.
    assert calendar(dt.date(2026, 12, 14))[0].effective == dt.date(2027, 1, 1)


def test_due_reminders() -> None:
    keys = [e.key for e in due_reminders(dt.date(2026, 12, 14))]
    assert keys == ["2027-01-01:year-change", "2027-01-01:quarterly"]
    assert due_reminders(dt.date(2027, 2, 10)) == []
    assert [e.key for e in due_reminders(dt.date(2027, 5, 2))] == ["2027-07-01:t4127-july"]


@pytest.mark.django_db
def test_reminder_tickets_are_opened_once_by_the_job() -> None:
    reset_tracker()
    made = create_reminders(dt.date(2026, 12, 14))
    assert len(made) == 2
    tickets = SupportRequest.objects.filter(kind=Kind.STATUTORY_UPDATE).order_by("pk")
    assert tickets[0].context["statutory_key"] == "2027-01-01:year-change"
    assert "CPP2" in tickets[0].description and "statutory_diff" in tickets[0].description
    labels = memory_tracker().issues[0].labels
    assert "statutory-update" in labels
    assert create_reminders(dt.date(2026, 12, 15)) == []  # once per event
    run = start_job(statutory_reminders_job, key="test")  # the A-08 job runs the same code
    assert run.pk is not None
    reset_tracker()


def test_published_page_is_in_step() -> None:
    start = dt.date(2027, 1, 1)
    assert PAGE.read_text(encoding="utf-8") == render_markdown(calendar(start), start, 12)
