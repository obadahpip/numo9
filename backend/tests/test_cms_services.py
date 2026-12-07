"""Q-03-T04 (workflow part) — save, publish, schedule and unpublish a page language.

Every save writes the next revision (1, 2, 3…) after validation; saving never changes what the
public sees; publish / schedule / unschedule / unpublish move the status and the published
revision, refused with a plain message when they don't apply.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.utils import timezone

from numo9.website_cms import services
from numo9.website_cms.errors import CmsError
from numo9.website_cms.models import ContentStatus, PageLocale, PageRevision
from numo9.website_cms.validation import ContentInvalid
from tests.cms_helpers import example, page_with_revision

pytestmark = pytest.mark.django_db


def test_every_save_is_a_new_revision() -> None:
    first = page_with_revision()
    second = page_with_revision(note="Same content, saved again")
    third = page_with_revision(page_blocks=[example("rich_text")], title="Pricing and plans")
    assert [first.number, second.number, third.number] == [1, 2, 3]
    loc = PageLocale.objects.get(pk=third.page_locale_id)
    assert loc.latest_revision == third and loc.published_revision is None
    assert loc.status == ContentStatus.DRAFT
    assert second.note == "Same content, saved again"
    assert PageRevision.objects.get(pk=first.pk).title == "Pricing"  # earlier versions kept


def test_invalid_content_or_title_stores_nothing() -> None:
    page_with_revision()
    bad = example("hero")
    del bad["data"]["heading"]
    with pytest.raises(ContentInvalid):
        page_with_revision(page_blocks=[bad])
    with pytest.raises(CmsError) as refused:
        page_with_revision(title="  ")
    assert refused.value.code == "cms.page.title_required"
    assert PageRevision.objects.count() == 1


def test_rich_text_is_stored_sanitised() -> None:
    revision = page_with_revision(page_blocks=[example("rich_text", html="<p>a<script>x</script>")])
    assert revision.blocks[0]["data"]["html"] == "<p>a</p>"


def test_slug_unique_per_language() -> None:
    page_with_revision()
    page_with_revision(key="pricing", locale="fr-ca", slug="tarifs")
    with pytest.raises(CmsError) as refused:
        page_with_revision(key="plans", slug="pricing")
    assert refused.value.code == "cms.page.slug_taken"
    assert "“pricing”" in refused.value.message
    page_with_revision(key="plans", locale="fr-ca", slug="pricing")  # other language: fine


def test_publish_then_saving_keeps_the_published_version(
    django_capture_on_commit_callbacks: Any,
) -> None:
    seen: list[tuple[str, str]] = []
    services.ON_PUBLISH.append(lambda loc, event: seen.append((loc.slug, event)))
    try:
        first = page_with_revision()
        with django_capture_on_commit_callbacks(execute=True):
            loc = services.publish(first.page_locale)
        assert (loc.status, loc.published_revision, loc.publish_at) == (
            ContentStatus.PUBLISHED,
            first,
            None,
        )
        assert seen == [("pricing", "published")]
        second = page_with_revision(title="New title")
        loc.refresh_from_db()
        assert loc.published_revision == first and loc.latest_revision == second
        assert loc.has_unpublished_changes and loc.status == ContentStatus.PUBLISHED
        with django_capture_on_commit_callbacks(execute=True):
            services.unpublish(loc)
        loc.refresh_from_db()
        assert loc.status == ContentStatus.ARCHIVED
        assert loc.published_revision is None
        assert seen[-1] == ("pricing", "unpublished")
        with pytest.raises(CmsError) as refused:
            services.unpublish(loc)
        assert refused.value.code == "cms.page.not_published"
        page_with_revision(title="Back")
        loc.refresh_from_db()
        assert loc.status == ContentStatus.DRAFT  # editing an archived page makes a draft
    finally:
        services.ON_PUBLISH.pop()


def test_schedule_and_unschedule() -> None:
    revision = page_with_revision()
    loc = revision.page_locale
    with pytest.raises(CmsError) as refused:
        services.schedule(loc, timezone.now() - dt.timedelta(minutes=1))
    assert refused.value.code == "cms.page.schedule_in_past"
    at = (timezone.now() + dt.timedelta(days=1)).replace(second=0, microsecond=0)
    loc = services.schedule(loc, at)
    assert (loc.status, loc.publish_at) == (ContentStatus.SCHEDULED, at)
    loc = services.unschedule(loc)
    assert (loc.status, loc.publish_at) == (ContentStatus.DRAFT, None)
    with pytest.raises(CmsError):
        services.unschedule(loc)
    services.publish(loc)
    loc = services.schedule(loc, at)
    loc = services.unschedule(loc)
    assert loc.status == ContentStatus.PUBLISHED  # back to what's on the site


def test_nothing_to_publish() -> None:
    page = services.create_page("empty")
    loc = PageLocale.objects.create(page=page, locale="en-ca", slug="empty")
    with pytest.raises(CmsError) as refused:
        services.publish(loc)
    assert refused.value.code == "cms.page.nothing_to_publish"
