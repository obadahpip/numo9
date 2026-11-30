"""R-01-T03 — nightly exchange-rate job: beat schedule, retry with backoff, one alert on failure.

Acceptance: the job stores the provider's rates of the last days; a feed that stays down is
retried and alerts once (on the last try), never once per retry.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from structlog.testing import capture_logs

from numo9.currencies import providers, tasks
from numo9.currencies.models import FeedRate
from numo9.currencies.providers import FetchResult, PublishedRate, RateFeedError
from numo9.jobs.models import JobStatus
from numo9.jobs.runtime import start_job
from tests.job_helpers import deliver

pytestmark = pytest.mark.django_db


class FakeProvider:
    key = "boc"
    label = "Fake Bank"

    def __init__(self, fail: int = 0) -> None:
        self.fail = fail
        self.calls: list[tuple[dt.date, dt.date]] = []

    def fetch(self, start: dt.date, end: dt.date) -> FetchResult:
        self.calls.append((start, end))
        if len(self.calls) <= self.fail:
            raise RateFeedError("Bank of Canada Valet answered HTTP 503")
        return FetchResult([PublishedRate(end, "USD", Decimal("1.3684"))])


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeProvider]:
    made = FakeProvider()
    monkeypatch.setitem(providers.PROVIDERS, "boc", lambda: made)
    yield made


def test_beat_runs_it_nightly_after_publication() -> None:
    entry = settings.CELERY_BEAT_SCHEDULE[tasks.FETCH_RATES]
    assert entry["task"] == tasks.FETCH_RATES == tasks.fetch_rates.name
    assert entry["schedule"].hour == {22}  # 17:13 / 18:13 Toronto, after 16:30 ET


def test_job_stores_the_last_seven_days(sent: list[dict[str, Any]], fake: FakeProvider) -> None:
    run = start_job(tasks.fetch_rates, key="fx-ok")
    result = deliver(tasks.fetch_rates, sent[0])
    start, end = fake.calls[0]
    assert (end - start).days == 6 and end == tasks.today_in_toronto()
    assert result["created"] == 1
    assert FeedRate.objects.get(currency="USD", date=end).rate == Decimal("1.3684")
    run.refresh_from_db()
    assert run.status == JobStatus.SUCCEEDED


def test_flaky_feed_is_retried_without_alert(
    sent: list[dict[str, Any]], fake: FakeProvider
) -> None:
    fake.fail = 2
    start_job(tasks.fetch_rates, key="fx-flaky")
    with capture_logs() as events:
        deliver(tasks.fetch_rates, sent[0])
    assert len(fake.calls) == 3
    assert not [e for e in events if e["event"] == "currencies.fx_feed.failed"]


def test_feed_down_alerts_once_when_tries_are_used_up(
    sent: list[dict[str, Any]], fake: FakeProvider
) -> None:
    fake.fail = 99
    run = start_job(tasks.fetch_rates, key="fx-down")
    with capture_logs() as events, pytest.raises(RateFeedError):
        deliver(tasks.fetch_rates, sent[0])
    run.refresh_from_db()
    assert run.status == JobStatus.DEAD
    assert len(fake.calls) == run.max_retries + 1 == 6
    alerts = [e for e in events if e["event"] == "currencies.fx_feed.failed"]
    assert len(alerts) == 1
    assert alerts[0]["log_level"] == "error" and alerts[0]["error"] == "RateFeedError"
    assert FeedRate.objects.count() == 0


def test_toronto_date() -> None:
    late = dt.datetime(2026, 11, 4, 3, 0, tzinfo=dt.UTC)  # 22:00 on the 3rd in Toronto
    assert tasks.today_in_toronto(late) == dt.date(2026, 11, 3)
