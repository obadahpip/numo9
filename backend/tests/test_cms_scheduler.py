"""Q-03-T06 — scheduled publishing job.

Acceptance (time-machine): a page scheduled for a minute goes live with that minute's tick, not
before; the published revision is the latest at that time; a scheduled blog post too; a second
run publishes nothing again; the job runs every minute on beat.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.conf import settings
from freezegun import freeze_time

from numo9.website_cms import services
from numo9.website_cms.models import BlogPost, ContentStatus, PageLocale
from numo9.website_cms.scheduler import publish_due
from numo9.website_cms.tasks import PUBLISH_JOB, publish_scheduled_job
from tests.cms_helpers import page_with_revision

pytestmark = pytest.mark.django_db
SAVED = dt.datetime(2026, 12, 7, 14, 0, tzinfo=dt.UTC)  # 09:00 Toronto
GO_LIVE = dt.datetime(2026, 12, 7, 15, 5, 40, tzinfo=dt.UTC)  # editor picked 10:05; seconds dropped


def test_page_goes_live_at_the_scheduled_minute(django_capture_on_commit_callbacks: Any) -> None:
    seen: list[str] = []
    services.ON_PUBLISH.append(lambda loc, event: seen.append(event))
    try:
        with freeze_time(SAVED):
            first = page_with_revision()
            loc = services.schedule(first.page_locale, GO_LIVE)
            assert loc.publish_at == GO_LIVE.replace(second=0)
            second = page_with_revision(title="Pricing for 2027")  # edited after scheduling
        with freeze_time(dt.datetime(2026, 12, 7, 15, 4, 59, tzinfo=dt.UTC)):
            assert publish_due() == {"pages": 0, "posts": 0}
        loc.refresh_from_db()
        assert loc.status == ContentStatus.SCHEDULED and loc.published_revision is None
        with (
            freeze_time(dt.datetime(2026, 12, 7, 15, 5, 0, 300000, tzinfo=dt.UTC)),
            django_capture_on_commit_callbacks(execute=True),
        ):
            assert publish_due() == {"pages": 1, "posts": 0}
        loc.refresh_from_db()
        assert loc.status == ContentStatus.PUBLISHED and loc.publish_at is None
        assert loc.published_revision == second  # the latest at go-live time
        assert loc.published_at == dt.datetime(2026, 12, 7, 15, 5, 0, 300000, tzinfo=dt.UTC)
        assert seen == ["scheduled_published"]
        with freeze_time(dt.datetime(2026, 12, 7, 15, 6, tzinfo=dt.UTC)):
            assert publish_due() == {"pages": 0, "posts": 0}  # never twice
    finally:
        services.ON_PUBLISH.pop()


def test_published_page_keeps_serving_until_the_scheduled_version() -> None:
    with freeze_time(SAVED):
        first = page_with_revision()
        services.publish(first.page_locale)
        page_with_revision(title="New prices")
        loc = services.schedule(first.page_locale, GO_LIVE)
    assert loc.published_revision == first and loc.status == ContentStatus.SCHEDULED
    with freeze_time(GO_LIVE):
        publish_due()
    loc.refresh_from_db()
    assert loc.published_revision.title == "New prices"


def test_blog_post_goes_live_and_job_runs_every_minute() -> None:
    post = BlogPost.objects.create(
        locale="en-ca",
        slug="year-end",
        title="Year-end checklist",
        body="<p>x</p>",
        status=ContentStatus.SCHEDULED,
        publish_at=GO_LIVE.replace(second=0),
    )
    with freeze_time(dt.datetime(2026, 12, 7, 15, 5, 1, tzinfo=dt.UTC)):
        result = publish_scheduled_job.run()  # the body; beat starts it with start_job
    assert result == {"pages": 0, "posts": 1}
    post.refresh_from_db()
    assert post.status == ContentStatus.PUBLISHED
    assert post.published_at == GO_LIVE.replace(second=0)
    entry = settings.CELERY_BEAT_SCHEDULE[PUBLISH_JOB]
    assert entry["task"] == PUBLISH_JOB == publish_scheduled_job.name
    assert str(entry["schedule"]._orig_minute) == "*"


def test_archived_or_draft_pages_are_left_alone() -> None:
    with freeze_time(SAVED):
        revision = page_with_revision()
    PageLocale.objects.filter(pk=revision.page_locale_id).update(publish_at=SAVED)
    with freeze_time(GO_LIVE):
        assert publish_due() == {"pages": 0, "posts": 0}
