"""H-06-T09 — daily batch expiry alert job (configurable days) → notifications (A-07, A-08).

Acceptance (freezegun): batch L-2311 (expiry 31 Dec 2026, 20 in stock) with the default 30 days
is not reported on 30 Nov, is reported on 1 Dec (30 days before) to the bookkeepers
(inventory.batch.expiring, link to the item's Batches/Serials tab), not again the same or the next
day, and once more as expired on 1 Jan 2027; a batch without stock and an undated batch are never
reported; the organisation's alert days change the horizon; the job is scheduled and runs."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.inventory.expiry import JOB, alert_all
from numo9.inventory.models import TrackingSettings
from numo9.notifications.models import Notification
from numo9.tenancy.context import org_context
from tests.job_helpers import deliver
from tests.tracking_helpers import batches, record, tracking_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = tracking_books()
    from numo9.accounts.models import User

    books["adviser"] = User.objects.get(email="sam@northstar.ca")  # people() of stock_books
    day = dt.date(2026, 11, 1)
    record(books, "stain", "20", batches(("L-2311", "20", "2026-06-20", "2026-12-31")), day=day)
    record(books, "stain", "5", batches(("L-EMPTY", "5", None, "2026-12-15")), day=day)
    record(books, "stain", "-5", batches(("L-EMPTY", "5")), day=day)  # nothing left
    record(books, "stain", "7", batches(("L-UNDATED", "7")), day=day)
    return books


def notes(books: dict[str, Any], key: str) -> list[Notification]:
    with org_context(books["org"]):
        return list(Notification.objects.filter(title_key=key).order_by("pk"))


def run_on(day: str) -> dict[str, int]:
    with freeze_time(f"{day} 16:00:00+00:00"):
        return alert_all()


def test_alert_fires_at_n_days_once_then_when_expired(books: dict[str, Any]) -> None:
    assert run_on("2026-11-30") == {"organisations": 1, "expiring": 0, "expired": 0}
    assert run_on("2026-12-01") == {"organisations": 1, "expiring": 1, "expired": 0}
    sent = notes(books, "notifications.inventory.expiring")
    assert {n.recipient for n in sent} == {books["owner"], books["adviser"]}
    first = sent[0]
    assert first.body_params["batch"] == "L-2311" and first.body_params["days"] == 30
    assert first.body_params["qty"] == "20" and first.body_params["date"] == "2026-12-31"
    assert f"/inventory/items/{books['stain'].public_id}/tracking?batch=" in first.link
    assert run_on("2026-12-01")["expiring"] == 0  # once
    assert run_on("2026-12-02")["expiring"] == 0
    assert run_on("2027-01-01") == {"organisations": 1, "expiring": 0, "expired": 1}
    assert len(notes(books, "notifications.inventory.expired")) == 2
    assert run_on("2027-01-02")["expired"] == 0


def test_alert_days_follow_the_setting(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        TrackingSettings(organisation=books["org"], expiry_alert_days=60).save()
    assert run_on("2026-11-01")["expiring"] == 1  # 60 days before 31 Dec


def test_the_daily_job_is_scheduled_and_runs(books: dict[str, Any], sent: list[Any]) -> None:
    from numo9.celery import app as celery_app
    from numo9.inventory.tasks import expiry_alerts
    from numo9.jobs.runtime import start_job

    entry = celery_app.conf.beat_schedule[JOB]
    assert entry["task"] == "numo9.inventory.expiry_alerts"
    with freeze_time("2026-12-10 16:00:00+00:00"):
        start_job(expiry_alerts, key="today")
        assert deliver(expiry_alerts, sent[0]) == {
            "organisations": 1,
            "expiring": 1,
            "expired": 0,
        }
