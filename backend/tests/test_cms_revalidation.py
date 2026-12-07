"""Q-03-T09 (backend part) — on-publish revalidation webhook to the website's ISR.

Acceptance: a published change is visible in under 60 s — publishing queues the webhook at
commit with the page's tags; the POST carries a verifiable HMAC-SHA256 signature over the exact
body; failures are retried with backoff (and ISR's 60 s revalidation remains the fallback).
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any
from unittest import mock

import pytest
import requests
from django.utils import timezone

from numo9.website_cms import revalidation, services
from numo9.website_cms.models import BlogPost, ContentStatus, FAQItem
from tests.cms_helpers import page_with_revision

pytestmark = pytest.mark.django_db
SECRET = "test-cms-revalidate-secret"  # noqa: S105 — test secret


@pytest.fixture
def configured(settings: Any) -> Any:
    settings.NUMO9_CMS_REVALIDATE_SECRET = SECRET
    settings.NUMO9_WEBSITE_URL = "https://www.numo9.test"
    settings.NUMO9_CMS_REVALIDATE_URL = ""
    return settings


def queued(messages: list[dict[str, Any]]) -> list[Any]:
    return [m for m in messages if m["task"] == revalidation.TASK_NAME]


def test_publish_queues_the_webhook_at_commit(
    configured: Any, sent: list[dict[str, Any]], django_capture_on_commit_callbacks: Any
) -> None:
    revision = page_with_revision()
    assert queued(sent) == []  # saving changes nothing public
    with django_capture_on_commit_callbacks(execute=True):
        services.publish(revision.page_locale)
    [message] = queued(sent)
    assert (
        message["task"] == "numo9.website_cms.revalidate" and revalidation.revalidate.queue == "io"
    )
    with django_capture_on_commit_callbacks(execute=True):
        services.unpublish(revision.page_locale)
    assert len(queued(sent)) == 2


def test_hooks_carry_the_right_tags(configured: Any) -> None:
    revision = page_with_revision(locale="fr-ca", slug="tarifs")
    with mock.patch.object(revalidation, "queue") as queue:
        revalidation.on_page(revision.page_locale, "published")
    queue.assert_called_once_with(["cms:page:fr-ca:tarifs", "cms:pages:fr-ca"], "page.published")
    post = BlogPost(locale="en-ca", slug="gst-basics")
    assert revalidation.blog_tags(post) == ["cms:post:en-ca:gst-basics", "cms:blog:en-ca"]
    with mock.patch.object(revalidation, "queue") as queue:
        FAQItem.objects.create(locale="en-ca", topic="pricing", question="Q?", answer="A")
    queue.assert_called_once_with(["cms:faq:en-ca", "cms"], "faq.changed")


def test_signed_post_is_verifiable(configured: Any) -> None:
    with mock.patch("numo9.website_cms.revalidation.requests.post") as post:
        post.return_value = mock.Mock(status_code=200, raise_for_status=lambda: None)
        assert revalidation.send(["cms:page:en-ca:pricing"], "page.published") == 200
    url, kwargs = post.call_args.args[0], post.call_args.kwargs
    assert url == "https://www.numo9.test/api/cms/revalidate"
    body: bytes = kwargs["data"]
    assert json.loads(body)["tags"] == ["cms:page:en-ca:pricing"]
    header = kwargs["headers"]["Numo9-Signature"]
    parts = dict(part.split("=", 1) for part in header.split(","))
    expected = hmac.new(SECRET.encode(), f"{parts['t']}.".encode() + body, hashlib.sha256)
    assert hmac.compare_digest(parts["v1"], expected.hexdigest())
    assert abs(int(parts["t"]) - int(timezone.now().timestamp())) < 5
    assert kwargs["timeout"] == 5
    assert revalidation.sign(b"{}", SECRET, 1700000000) == (
        "t=1700000000,v1=" + hmac.new(SECRET.encode(), b"1700000000.{}", hashlib.sha256).hexdigest()
    )


def test_failures_retry_with_backoff(configured: Any) -> None:
    with (
        mock.patch.object(
            revalidation, "send", side_effect=requests.ConnectionError("website down")
        ),
        mock.patch.object(
            revalidation.revalidate, "retry", side_effect=RuntimeError("retry")
        ) as retry,
        pytest.raises(RuntimeError),
    ):
        revalidation.revalidate.apply(args=[["cms"], "page.published"], throw=True)
    assert retry.call_args.kwargs["countdown"] == 2


def test_nothing_sent_without_a_secret(
    settings: Any, sent: list[dict[str, Any]], django_capture_on_commit_callbacks: Any
) -> None:
    settings.NUMO9_CMS_REVALIDATE_SECRET = ""
    revision = page_with_revision()
    with django_capture_on_commit_callbacks(execute=True):
        services.publish(revision.page_locale)
    assert queued(sent) == []


def test_blog_publication_from_the_scheduler_queues_it(
    configured: Any, sent: list[dict[str, Any]], django_capture_on_commit_callbacks: Any
) -> None:
    from numo9.website_cms.scheduler import publish_due

    BlogPost.objects.create(
        locale="en-ca",
        slug="soon",
        title="Soon",
        body="<p>x</p>",
        status=ContentStatus.SCHEDULED,
        publish_at=timezone.now(),
    )
    with django_capture_on_commit_callbacks(execute=True):
        publish_due()
    assert len(queued(sent)) == 1
