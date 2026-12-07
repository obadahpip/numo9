"""X-03-T01 — CMS translations: a page groups its language versions (EN and FR linked), each with
its own localised slug and status; a language is published with its own content only.

- EN and FR versions of one page are linked (the ``Page`` is the translation group) and the
  public API names the other language's address (``alternates``);
- publishing or scheduling a language whose latest version has no blocks is refused
  (``cms.page.body_required``): nothing is copied from English;
- ``translated_from`` links a translation to its source revision; ``translation_status`` says
  when the source changed since (outdated) — invalid sources are refused.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.test import Client
from django.utils import timezone

from numo9.website_cms import services
from numo9.website_cms.errors import CmsError
from numo9.website_cms.models import ContentStatus, PageLocale
from tests.cms_helpers import example, page_with_revision

pytestmark = pytest.mark.django_db

FRENCH = [example("hero", heading="Des forfaits pour chaque entreprise"), example("cta")]


def test_en_and_fr_versions_are_linked_with_their_own_slug_and_status() -> None:
    en = page_with_revision()
    fr = page_with_revision(
        locale="fr-ca", slug="tarifs", title="Tarifs", page_blocks=FRENCH, translated_from=en
    )
    assert en.page_locale.page_id == fr.page_locale.page_id  # one translation group
    services.publish(en.page_locale)
    rows = {row["locale"]: row for row in services.translation_status(en.page_locale.page)}
    assert rows["en-ca"] == {
        "locale": "en-ca",
        "slug": "pricing",
        "status": ContentStatus.PUBLISHED,
        "live": True,
        "version": 1,
        "translated_from": None,
        "outdated": False,
    }
    assert rows["fr-ca"]["slug"] == "tarifs" and rows["fr-ca"]["status"] == ContentStatus.DRAFT
    assert rows["fr-ca"]["translated_from"] == {"locale": "en-ca", "version": 1}
    assert rows["fr-ca"]["live"] is False and rows["fr-ca"]["outdated"] is False
    services.publish(fr.page_locale)
    body = Client().get("/api/public/v1/cms/pages/en-ca/pricing/").json()
    assert body["alternates"] == [{"locale": "fr-ca", "slug": "tarifs"}]
    french = Client().get("/api/public/v1/cms/pages/fr-ca/tarifs/").json()
    assert french["alternates"] == [{"locale": "en-ca", "slug": "pricing"}]
    assert french["blocks"][0]["data"]["heading"] == "Des forfaits pour chaque entreprise"


def test_french_publish_is_blocked_without_french_body() -> None:
    en = page_with_revision()
    services.publish(en.page_locale)
    fr = page_with_revision(locale="fr-ca", slug="tarifs", title="Tarifs", page_blocks=[])
    with pytest.raises(CmsError) as refused:
        services.publish(fr.page_locale)
    assert refused.value.code == "cms.page.body_required"
    with pytest.raises(CmsError) as later:
        services.schedule(fr.page_locale, timezone.now() + dt.timedelta(days=1))
    assert later.value.code == "cms.page.body_required"
    loc = PageLocale.objects.get(pk=fr.page_locale_id)
    assert loc.status == ContentStatus.DRAFT and loc.published_revision is None
    # nothing was copied from English: the French address is still not on the site
    assert Client().get("/api/public/v1/cms/pages/fr-ca/tarifs/").status_code == 404
    # with its own content, French publishes
    page_with_revision(locale="fr-ca", slug="tarifs", title="Tarifs", page_blocks=FRENCH)
    assert services.publish(fr.page_locale).status == ContentStatus.PUBLISHED


def test_translation_shows_outdated_when_its_source_changes() -> None:
    en = page_with_revision()
    page_with_revision(
        locale="fr-ca", slug="tarifs", title="Tarifs", page_blocks=FRENCH, translated_from=en
    )
    page_with_revision(title="Pricing and plans")  # English v2
    rows = {row["locale"]: row for row in services.translation_status(en.page_locale.page)}
    assert rows["fr-ca"]["outdated"] is True and rows["en-ca"]["version"] == 2
    # the translator updates French from English v2: up to date again; the link is kept
    en2 = PageLocale.objects.get(pk=en.page_locale_id).latest_revision
    page_with_revision(
        locale="fr-ca",
        slug="tarifs",
        title="Tarifs et forfaits",
        page_blocks=FRENCH,
        translated_from=en2,
    )
    page_with_revision(locale="fr-ca", slug="tarifs", title="Tarifs", page_blocks=FRENCH)
    rows = {row["locale"]: row for row in services.translation_status(en.page_locale.page)}
    assert rows["fr-ca"]["translated_from"] == {"locale": "en-ca", "version": 2}
    assert rows["fr-ca"]["outdated"] is False


def test_translation_source_must_be_the_same_page_in_another_language() -> None:
    en = page_with_revision()
    other = page_with_revision(key="about", slug="about", title="About")
    with pytest.raises(CmsError) as wrong_page:
        page_with_revision(
            locale="fr-ca",
            slug="tarifs",
            title="Tarifs",
            page_blocks=FRENCH,
            translated_from=other,
        )
    assert wrong_page.value.code == "cms.page.translation_source_invalid"
    with pytest.raises(CmsError) as same_language:
        page_with_revision(title="Pricing", translated_from=en)
    assert same_language.value.code == "cms.page.translation_source_invalid"
    assert not PageLocale.objects.filter(locale="fr-ca").exists()


def test_slug_collision_is_per_language() -> None:
    page_with_revision()
    page_with_revision(locale="fr-ca", slug="tarifs", title="Tarifs", page_blocks=FRENCH)
    with pytest.raises(CmsError) as taken:
        page_with_revision(
            key="plans", locale="fr-ca", slug="tarifs", title="Forfaits", page_blocks=FRENCH
        )
    assert taken.value.code == "cms.page.slug_taken"
    # the English slug "tarifs" is free: another language
    page_with_revision(key="plans", slug="tarifs", title="Plans")
