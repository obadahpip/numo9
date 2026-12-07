"""Q-03-T07 — public content API: pages, blog, FAQ (published only, cached).

Acceptance: a draft is never returned publicly — a page never published, scheduled but not yet
live, archived, or a save made after publishing is never served; anyone can read published
content without a session; answers are cached and a publication makes them stale at once.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.website_cms import services
from numo9.website_cms.models import BlogPost, ContentStatus, FAQItem, MediaAsset
from tests.cms_helpers import example, page_with_revision

pytestmark = pytest.mark.django_db
BASE = "/api/public/v1/cms"


@pytest.fixture
def anon() -> Client:
    return Client()


def get(client: Client, path: str) -> Any:
    response = client.get(f"{BASE}/{path}")
    return response


def test_draft_is_never_returned(anon: Client, django_capture_on_commit_callbacks: Any) -> None:
    first = page_with_revision(title="Pricing (draft)")
    assert get(anon, "pages/en-ca/pricing/").status_code == 404
    with django_capture_on_commit_callbacks(execute=True):
        services.publish(first.page_locale)
    page_with_revision(title="Pricing — next year's draft", page_blocks=[example("rich_text")])
    response = get(anon, "pages/en-ca/pricing/")
    assert response.status_code == 200
    assert response["Cache-Control"] == "public, max-age=60"
    body = response.json()
    assert body["title"] == "Pricing (draft)" and body["version"] == 1
    assert [b["type"] for b in body["blocks"]] == ["hero", "cta"]
    assert "next year" not in response.content.decode()


def test_scheduled_and_archived_pages(anon: Client) -> None:
    revision = page_with_revision()
    services.schedule(revision.page_locale, timezone.now() + dt.timedelta(days=1))
    assert get(anon, "pages/en-ca/pricing/").status_code == 404  # not live yet
    services.publish(revision.page_locale)
    assert get(anon, "pages/en-ca/pricing/").status_code == 200
    services.unpublish(revision.page_locale)
    response = get(anon, "pages/en-ca/pricing/")
    assert response.status_code == 404
    assert response.json()["code"] == "cms.page.not_found"
    assert get(anon, "pages/de-de/pricing/").status_code == 404
    assert get(anon, "pages/en-ca/nowhere/").json()["code"] == "cms.page.not_found"


def test_page_body_alternates_media_and_faq_topics(anon: Client) -> None:
    asset = MediaAsset.objects.create(
        file_key="cms/x/a.png",
        filename="a.png",
        content_type="image/png",
        size=1,
        sha256="0" * 64,
        width=1200,
        height=630,
        alt_text_en="Invoice editor",
        alt_text_fr="Éditeur de factures",
    )
    blocks = [
        example("hero", image=str(asset.public_id)),
        {"id": "faq-1", "type": "faq", "data": {"source": "topic", "topic": "pricing"}},
    ]
    en = page_with_revision(page_blocks=blocks, meta_description="Plans for every business")
    fr = page_with_revision(locale="fr-ca", slug="tarifs", title="Tarifs", page_blocks=blocks)
    services.publish(en.page_locale)
    FAQItem.objects.create(
        locale="en-ca",
        topic="pricing",
        question="Do accountants pay?",
        answer="<p>No.</p>",
        status=ContentStatus.PUBLISHED,
        position=1,
    )
    FAQItem.objects.create(locale="en-ca", topic="pricing", question="Hidden draft", answer="x")
    body = get(anon, "pages/en-CA/pricing/").json()
    assert body["alternates"] == []  # French not published yet
    assert (
        body["meta_title"] == "Pricing" and body["meta_description"] == "Plans for every business"
    )
    assert body["media"][str(asset.public_id)]["alt"] == "Invoice editor"
    assert body["media"][str(asset.public_id)]["width"] == 1200
    assert body["faq_topics"] == {
        "pricing": [
            {
                "topic": "pricing",
                "question": "Do accountants pay?",
                "answer": "<p>No.</p>",
                "position": 1,
            }
        ]
    }
    services.publish(fr.page_locale)
    body = get(anon, "pages/en-ca/pricing/").json()
    assert body["alternates"] == [{"locale": "fr-ca", "slug": "tarifs"}]
    french = get(anon, "pages/fr-ca/tarifs/").json()
    assert french["media"][str(asset.public_id)]["alt"] == "Éditeur de factures"
    assert french["faq_topics"] == {"pricing": []}  # no French item published
    listing = get(anon, "pages/en-ca/").json()
    assert [(p["key"], p["slug"]) for p in listing] == [("pricing", "pricing")]


def test_cached_and_made_stale_by_a_publication(
    anon: Client, django_capture_on_commit_callbacks: Any, django_assert_max_num_queries: Any
) -> None:
    first = page_with_revision()
    with django_capture_on_commit_callbacks(execute=True):
        services.publish(first.page_locale)
    get(anon, "pages/en-ca/pricing/")
    with django_assert_max_num_queries(0):
        assert get(anon, "pages/en-ca/pricing/").json()["version"] == 1  # served from cache
    page_with_revision(title="Prices")
    with django_capture_on_commit_callbacks(execute=True):
        services.publish(first.page_locale)
    assert get(anon, "pages/en-ca/pricing/").json()["title"] == "Prices"  # not the cached v1


def test_blog_published_only_newest_first_with_alternates(anon: Client) -> None:
    now = timezone.now()
    old = BlogPost.objects.create(
        locale="en-ca",
        slug="gst-basics",
        title="GST basics",
        body="<p>GST</p>",
        status=ContentStatus.PUBLISHED,
        published_at=now - dt.timedelta(days=3),
        topic="tax",
    )
    BlogPost.objects.create(
        translation_key=old.translation_key,
        locale="fr-ca",
        slug="tps-notions",
        title="Notions de TPS",
        body="<p>TPS</p>",
        status=ContentStatus.PUBLISHED,
        published_at=now - dt.timedelta(days=3),
    )
    BlogPost.objects.create(
        locale="en-ca",
        slug="payroll-2027",
        title="Payroll in 2027",
        body="<p>x</p>",
        status=ContentStatus.PUBLISHED,
        published_at=now - dt.timedelta(days=1),
        topic="payroll",
    )
    BlogPost.objects.create(locale="en-ca", slug="secret", title="Draft", body="<p>x</p>")
    BlogPost.objects.create(
        locale="en-ca",
        slug="soon",
        title="Soon",
        body="<p>x</p>",
        status=ContentStatus.SCHEDULED,
        publish_at=now + dt.timedelta(days=1),
    )
    listing = get(anon, "blog/en-ca/").json()
    assert (listing["count"], listing["pages"]) == (2, 1)
    assert [p["slug"] for p in listing["results"]] == ["payroll-2027", "gst-basics"]
    assert [p["slug"] for p in get(anon, "blog/en-ca/?topic=tax").json()["results"]] == [
        "gst-basics"
    ]
    post = get(anon, "blog/en-ca/gst-basics/").json()
    assert post["body"] == "<p>GST</p>"
    assert post["alternates"] == [{"locale": "fr-ca", "slug": "tps-notions"}]
    for hidden in ("secret", "soon", "nothing"):
        response = get(anon, f"blog/en-ca/{hidden}/")
        assert response.status_code == 404 and response.json()["code"] == "cms.blog.not_found"


def test_faq_published_in_order(anon: Client) -> None:
    for position, (question, status) in enumerate(
        [("B?", ContentStatus.PUBLISHED), ("A?", ContentStatus.PUBLISHED), ("Draft?", "draft")]
    ):
        FAQItem.objects.create(
            locale="en-ca",
            topic="general",
            question=question,
            answer="<p>x</p>",
            position=10 - position,
            status=status,
        )
    FAQItem.objects.create(
        locale="en-ca",
        topic="pricing",
        question="P?",
        answer="<p>x</p>",
        status=ContentStatus.PUBLISHED,
    )
    assert [f["question"] for f in get(anon, "faq/en-ca/?topic=general").json()] == ["A?", "B?"]
    assert len(get(anon, "faq/en-ca/").json()) == 3
    assert get(anon, "faq/fr-ca/").json() == []


def test_no_session_needed_and_no_write(anon: Client) -> None:
    revision = page_with_revision()
    services.publish(revision.page_locale)
    assert anon.post(f"{BASE}/pages/en-ca/pricing/", {}).status_code in (403, 405)
    assert get(Client(enforce_csrf_checks=True), "pages/en-ca/pricing/").status_code == 200
