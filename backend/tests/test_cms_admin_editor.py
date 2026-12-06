"""Q-03-T04 — the page editor in the Django admin: block forms, reorder, language tabs, status,
schedule.

Acceptance: the editor saves a revision per save. Also: blocks are typed forms built from the
schemas (no raw JSON), add / move / remove re-render without saving, problems are shown on the
block and nothing is stored, both language tabs work, publish / schedule / cancel / take off the
site from the status panel, blog and FAQ rich text sanitised, only platform staff get in.
"""

from __future__ import annotations

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from numo9.website_cms import editor
from numo9.website_cms.models import BlogPost, ContentStatus, FAQItem, Page, PageLocale
from tests.cms_helpers import editor_client, example, page_with_revision
from tests.workspace_helpers import user

pytestmark = pytest.mark.django_db


def locale_url(page: Page, locale: str = "en-ca") -> str:
    return reverse("admin:website_cms_page_locale", args=[page.pk, locale])


def form_data(rows: list[dict[str, Any]], **header: str) -> dict[str, Any]:
    """POST body of the editor for these blocks (as the browser would send it)."""
    data: dict[str, Any] = {
        "slug": "pricing",
        "title": "Pricing",
        "meta_title": "",
        "meta_description": "",
        "note": "",
        **header,
    }
    prefixes = []
    for n, block in enumerate(rows, start=1):
        prefix = f"b{n}"
        prefixes.append(prefix)
        for key, value in editor.initial(block).items():
            if value is True:
                data[f"{prefix}-{key}"] = "on"
            elif value is not False:
                data[f"{prefix}-{key}"] = value
    data["block_prefixes"] = ",".join(prefixes)
    return data


@pytest.fixture
def browser() -> Client:
    return editor_client()


@pytest.fixture
def page() -> Page:
    return Page.objects.create(key="pricing", kind="standard")


def test_add_page_opens_the_english_editor(browser: Client) -> None:
    response = browser.post(
        reverse("admin:website_cms_page_add"), {"key": "for-accountants", "kind": "landing"}
    )
    created = Page.objects.get(key="for-accountants")
    assert response.status_code == 302 and response["Location"] == locale_url(created)
    screen = browser.get(response["Location"])
    assert screen.status_code == 200
    html = screen.content.decode()
    assert "No blocks yet" in html and "Not written" in html
    assert 'aria-current="page">English (Canada)' in html
    assert locale_url(created, "fr-ca") in html  # the French tab


def test_editor_saves_a_revision_per_save(browser: Client, page: Page) -> None:
    rows = [example("hero"), example("feature_grid"), example("cta")]
    response = browser.post(locale_url(page), {**form_data(rows), "action": "save"})
    assert response.status_code == 302
    loc = PageLocale.objects.get(page=page, locale="en-ca")
    assert loc.latest_revision is not None and loc.latest_revision.number == 1
    assert loc.latest_revision.blocks == rows  # typed forms round-trip to the same blocks
    again = browser.post(locale_url(page), {**form_data(rows), "action": "save"})
    assert again.status_code == 302
    third = browser.post(
        locale_url(page), {**form_data(rows, note="New intro"), "action": "save"}, follow=True
    )
    assert "Version 3 saved." in third.content.decode()
    loc.refresh_from_db()
    assert [r.number for r in loc.revisions.all()] == [3, 2, 1]
    assert loc.latest_revision.note == "New intro"
    assert loc.status == ContentStatus.DRAFT and loc.published_revision is None


def test_stored_blocks_open_as_forms(browser: Client, page: Page) -> None:
    page_with_revision(page_blocks=[example("comparison"), example("product_highlight")])
    html = browser.get(locale_url(page)).content.decode()
    assert 'name="b1-rows"' in html and "GST/HST return prepared from your books | yes | no" in html
    assert 'name="b1-columns"' in html and "Numo9 | yes" in html
    assert 'name="b2-bullets"' in html and "Pay stubs by email\nDirect-deposit file" in html
    assert 'name="b2-link__href" value="/products/payroll"' in html
    assert "Version 1, saved" in html


def test_add_move_and_remove_rerender_without_saving(browser: Client, page: Page) -> None:
    rows = [example("hero"), example("cta")]
    added = browser.post(locale_url(page), {**form_data(rows), "action": "add", "add_type": "faq"})
    html = added.content.decode()
    assert added.status_code == 200 and "Changes on this screen aren't saved yet." in html
    assert 'name="b3-type" value="faq"' in html and 'name="b3-id" value="faq-1"' in html
    assert not PageLocale.objects.filter(page=page).exists()

    moved = browser.post(locale_url(page), {**form_data(rows), "action": "move:2:up"})
    html = moved.content.decode()
    assert 'name="b1-type" value="cta"' in html and 'name="b2-type" value="hero"' in html

    data = form_data([*rows, example("rich_text")])
    data["b2-delete"] = "on"
    browser.post(locale_url(page), {**data, "action": "save"})
    loc = PageLocale.objects.get(page=page, locale="en-ca")
    assert [b["type"] for b in loc.latest_revision.blocks] == ["hero", "rich_text"]  # type: ignore[union-attr]


def test_problems_shown_on_the_block_and_nothing_stored(browser: Client, page: Page) -> None:
    bad = example("hero")
    data = form_data([example("cta"), bad])
    data["b2-heading"] = ""
    data["b2-primary_cta__href"] = "javascript:alert(1)"
    response = browser.post(locale_url(page), {**data, "action": "save"})
    html = response.content.decode()
    assert response.status_code == 200
    assert "Nothing was saved" in html
    assert "<strong>heading</strong>: Add the heading." in html
    assert "<strong>primary_cta.href</strong>: Use a site path" in html
    assert not PageLocale.objects.filter(page=page).exists()


def test_slug_taken_and_header_errors(browser: Client, page: Page) -> None:
    page_with_revision(key="plans", slug="pricing")
    taken = browser.post(locale_url(page), {**form_data([example("cta")]), "action": "save"})
    assert "already uses the address “pricing”" in taken.content.decode()
    bad = browser.post(
        locale_url(page), {**form_data([example("cta")], slug="Not a slug"), "action": "save"}
    )
    assert "Review the address and title" in bad.content.decode()
    assert not PageLocale.objects.filter(page=page).exists()


def test_french_tab_is_its_own_language(browser: Client, page: Page) -> None:
    page_with_revision()
    fr_url = locale_url(page, "fr-ca")
    browser.post(
        fr_url, {**form_data([example("cta")], slug="tarifs", title="Tarifs"), "action": "save"}
    )
    fr = PageLocale.objects.get(page=page, locale="fr-ca")
    assert (fr.slug, fr.latest_revision.title) == ("tarifs", "Tarifs")  # type: ignore[union-attr]
    listing = browser.get(reverse("admin:website_cms_page_changelist")).content.decode()
    assert listing.count("Draft") >= 2
    change = browser.get(reverse("admin:website_cms_page_change", args=[page.pk])).content.decode()
    assert "/fr-ca/tarifs" in change and "/en-ca/pricing" in change
    assert browser.get(locale_url(page, "de-de")).status_code == 404


def test_save_and_publish_then_status_panel(browser: Client, page: Page) -> None:
    rows = [example("hero")]
    browser.post(locale_url(page), {**form_data(rows), "action": "save_publish"})
    loc = PageLocale.objects.get(page=page, locale="en-ca")
    assert loc.status == ContentStatus.PUBLISHED and loc.published_revision.number == 1  # type: ignore[union-attr]

    browser.post(locale_url(page), {**form_data(rows, title="Prices"), "action": "save"})
    html = browser.get(locale_url(page)).content.decode()
    assert "Published · unpublished changes" in html and "Publish latest version now" in html

    toronto = (timezone.now() + dt.timedelta(days=2)).astimezone(ZoneInfo("America/Toronto"))
    when = toronto.strftime("%Y-%m-%dT%H:%M")
    response = browser.post(
        locale_url(page), {"action": "schedule", "publish_at": when}, follow=True
    )
    assert "goes live on" in response.content.decode()
    loc.refresh_from_db()
    assert loc.status == ContentStatus.SCHEDULED
    assert loc.publish_at is not None
    assert loc.publish_at.astimezone(ZoneInfo("America/Toronto")).strftime("%Y-%m-%dT%H:%M") == when
    assert loc.published_revision.number == 1  # type: ignore[union-attr]

    browser.post(locale_url(page), {"action": "unschedule"})
    loc.refresh_from_db()
    assert loc.status == ContentStatus.PUBLISHED and loc.publish_at is None

    past = (timezone.now() - dt.timedelta(hours=1)).astimezone(ZoneInfo("America/Toronto"))
    refused = browser.post(
        locale_url(page),
        {"action": "schedule", "publish_at": past.strftime("%Y-%m-%dT%H:%M")},
        follow=True,
    )
    assert "Choose a publication time in the future." in refused.content.decode()

    browser.post(locale_url(page), {"action": "publish"})
    loc.refresh_from_db()
    assert loc.published_revision.number == 2
    browser.post(locale_url(page), {"action": "unpublish"})
    loc.refresh_from_db()
    assert loc.status == ContentStatus.ARCHIVED and loc.published_revision is None


def test_blog_and_faq_rich_text_sanitised(browser: Client) -> None:
    response = browser.post(
        reverse("admin:website_cms_blogpost_add"),
        {
            "locale": "en-ca",
            "slug": "gst-hst-basics",
            "title": "GST/HST basics",
            "excerpt": "",
            "body": "<p>Hi</p><script>steal()</script>",
            "author_name": "Numo9",
            "topic": "tax",
            "meta_description": "",
            "status": "published",
            "translation_key": "6f1c7a9e-0d2b-4c1e-9a43-3b2f1f7c0a11",
        },
    )
    assert response.status_code == 302, response.content.decode()[:2000]
    post = BlogPost.objects.get(slug="gst-hst-basics")
    assert post.body == "<p>Hi</p>" and post.published_at is not None
    browser.post(
        reverse("admin:website_cms_faqitem_add"),
        {
            "locale": "en-ca",
            "topic": "pricing",
            "question": "Do accountants pay?",
            "answer": '<p onclick="x()">Never.</p>',
            "position": "1",
            "status": "published",
            "translation_key": "0b7d2c1e-5f3a-4e8b-9c6d-1a2b3c4d5e6f",
        },
    )
    assert FAQItem.objects.get().answer == "<p>Never.</p>"
    scheduled = browser.post(
        reverse("admin:website_cms_blogpost_add"),
        {
            "locale": "en-ca",
            "slug": "later",
            "title": "Later",
            "body": "<p>x</p>",
            "status": "scheduled",
            "translation_key": "1b7d2c1e-5f3a-4e8b-9c6d-1a2b3c4d5e6f",
        },
    )
    assert scheduled.status_code == 200 and "Choose when to publish." in scheduled.content.decode()


def test_only_platform_staff_get_in(page: Page) -> None:
    outsider = Client()
    outsider.force_login(user("owner@maple.ca"))
    response = outsider.get(locale_url(page))
    assert response.status_code == 302 and "/admin/login/" in response["Location"]
    assert Client().get(locale_url(page)).status_code == 302
    assert (
        editor_client().get(reverse("admin:website_cms_page_delete", args=[page.pk])).status_code
        == 403
    )
