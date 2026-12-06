"""Q-03-T05 — revisions: history list, comparison, rollback that creates a new revision.

Acceptance: rollback restores content — the restored version is a new revision equal in
content to the one chosen, naming it; earlier revisions are untouched.
"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

from numo9.website_cms import revisions, services
from numo9.website_cms.errors import CmsError
from numo9.website_cms.models import MediaAsset, PageLocale, PageRevision
from numo9.website_cms.validation import ContentInvalid
from tests.cms_helpers import editor_client, example, page_with_revision, staff_user

pytestmark = pytest.mark.django_db


def three_versions() -> PageLocale:
    page_with_revision(page_blocks=[example("hero"), example("cta")], title="Pricing")
    page_with_revision(
        page_blocks=[example("hero", heading="Simple prices"), example("cta")], title="Prices"
    )
    last = page_with_revision(
        page_blocks=[example("cta"), example("hero", heading="Simple prices"), example("faq")],
        title="Prices",
        meta_description="Packages for every business",
    )
    return last.page_locale


def test_rollback_restores_content_as_a_new_revision() -> None:
    loc = three_versions()
    editor = staff_user("restorer@numo9.ca")
    restored = revisions.rollback(loc, 1, user=editor)
    original = PageRevision.objects.get(page_locale=loc, number=1)
    assert restored.number == 4
    assert restored.content() == original.content()
    assert restored.restored_from == original and restored.created_by == editor
    assert restored.note == "Restored from version 1"
    loc.refresh_from_db()
    assert loc.latest_revision == restored
    assert loc.revisions.count() == 4  # nothing rewritten or removed
    assert PageRevision.objects.get(page_locale=loc, number=3).title == "Prices"


def test_rollback_keeps_the_published_version_until_publish() -> None:
    loc = three_versions()
    services.publish(loc)
    revisions.rollback(loc, 1)
    loc.refresh_from_db()
    assert loc.published_revision.number == 3  # type: ignore[union-attr]
    services.publish(loc)
    loc.refresh_from_db()
    assert loc.published_revision.title == "Pricing"  # type: ignore[union-attr]


def test_rollback_revalidates_and_refuses_unknown_versions() -> None:
    asset = MediaAsset.objects.create(
        file_key="cms/x/img.png",
        filename="img.png",
        content_type="image/png",
        size=1,
        sha256="0" * 64,
        width=1,
        height=1,
        alt_text_en="Logo",
    )
    first = page_with_revision(page_blocks=[example("image", media=str(asset.public_id))])
    page_with_revision(page_blocks=[example("cta")])
    MediaAsset.objects.filter(pk=asset.pk).update(archived_at="2026-12-01T00:00:00Z")
    with pytest.raises(ContentInvalid):
        revisions.rollback(first.page_locale, 1)
    with pytest.raises(CmsError) as refused:
        revisions.rollback(first.page_locale, 9)
    assert refused.value.code == "cms.page.revision_not_found"


def test_compare_by_block_id() -> None:
    loc = three_versions()
    one, two, three = (PageRevision.objects.get(page_locale=loc, number=n) for n in (1, 2, 3))
    first = revisions.compare(one, two)
    assert first.fields == ["title"] and first.changed == ["hero-1"]
    assert first.added == first.removed == first.moved == []
    assert ("-", '-  "heading": "Numbers build a brighter tomorrow",') in first.lines
    assert ("+", '+  "heading": "Simple prices",') in first.lines
    second = revisions.compare(two, three)
    assert second.added == ["faq-1"] and second.moved == ["cta-1", "hero-1"]
    assert second.fields == ["meta_description"] and second.changed == []
    assert revisions.compare(one, one).identical


@pytest.fixture
def browser() -> Client:
    return editor_client()


def test_history_screen_compare_and_restore(browser: Client) -> None:
    loc = three_versions()
    services.publish(loc)
    page = loc.page
    history = browser.get(reverse("admin:website_cms_page_history", args=[page.pk, "en-ca"]))
    html = history.content.decode()
    assert history.status_code == 200
    assert html.index('data-version="3"') < html.index('data-version="1"')
    assert "on the site</strong> · latest" in html
    assert "Restore version 1" in html and "Restore version 3" not in html
    assert "?from=2&amp;to=3" in html

    compare = browser.get(
        reverse("admin:website_cms_page_compare", args=[page.pk, "en-ca"]) + "?from=1&to=2"
    )
    text = compare.content.decode()
    assert "Page fields changed: title" in text and "Blocks changed: hero-1" in text
    assert "Simple prices" in text
    missing = reverse("admin:website_cms_page_compare", args=[page.pk, "en-ca"]) + "?to=9"
    assert browser.get(missing).status_code == 404

    url = reverse("admin:website_cms_page_rollback", args=[page.pk, "en-ca", 1])
    assert browser.get(url).status_code == 302  # only POST restores
    assert loc.revisions.count() == 3
    done = browser.post(url, follow=True)
    assert "Version 1 restored as version 4." in done.content.decode()
    loc.refresh_from_db()
    latest = loc.latest_revision
    assert latest is not None and latest.number == 4
    assert latest.content() == PageRevision.objects.get(page_locale=loc, number=1).content()
    editor_html = browser.get(reverse("admin:website_cms_page_locale", args=[page.pk, "en-ca"]))
    assert "History and earlier versions" in editor_html.content.decode()
    nothing = browser.get(reverse("admin:website_cms_page_history", args=[page.pk, "fr-ca"]))
    assert nothing.status_code == 404
