"""Q-03-T02 — CMS models: Page, PageLocale, PageRevision (append-only), BlogPost, FAQItem,
MediaAsset (platform-level).

Acceptance (migration clean): the migration applies on the reused test database, the models are
platform models (allow-list, not organisation-owned) and the database holds the rules — slug
unique per locale, one row per page × locale, a scheduled locale has a time, a published one a
revision, revisions append-only (model and trigger), media alt text required.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import IntegrityError, ProgrammingError, transaction
from django.utils import timezone

from numo9.tenancy.checks import PLATFORM_MODELS
from numo9.website_cms.models import (
    BlogPost,
    ContentStatus,
    FAQItem,
    MediaAsset,
    Page,
    PageLocale,
    PageRevision,
    RevisionAppendOnly,
)

pytestmark = pytest.mark.django_db

LABELS = {
    "website_cms.Page",
    "website_cms.PageLocale",
    "website_cms.PageRevision",
    "website_cms.BlogPost",
    "website_cms.FAQItem",
    "website_cms.MediaAsset",
}


def _locale(key: str = "pricing", locale: str = "en-ca", slug: str = "pricing") -> PageLocale:
    page, _ = Page.objects.get_or_create(key=key)
    return PageLocale.objects.create(page=page, locale=locale, slug=slug)


def _media(**fields: Any) -> MediaAsset:
    values: dict[str, Any] = {
        "file_key": f"cms/2026/12/{timezone.now().timestamp()}/hero.png",
        "filename": "hero.png",
        "content_type": "image/png",
        "size": 1024,
        "sha256": "0" * 64,
        "width": 1600,
        "height": 900,
        "alt_text_en": "The invoice editor on a laptop",
    }
    values.update(fields)
    return MediaAsset.objects.create(**values)


def test_platform_models_not_org_owned() -> None:
    assert LABELS <= PLATFORM_MODELS


def test_page_locale_and_revisions() -> None:
    en = _locale()
    fr = PageLocale.objects.create(page=en.page, locale="fr-ca", slug="tarifs")
    first = PageRevision.objects.create(page_locale=en, number=1, title="Pricing")
    second = PageRevision.objects.create(
        page_locale=en, number=2, title="Pricing", blocks=[{"id": "cta-1", "type": "cta"}]
    )
    en.latest_revision = second
    en.save()
    assert en.has_unpublished_changes
    assert list(en.revisions.all()) == [second, first]  # newest first
    assert second.content()["blocks"] == [{"id": "cta-1", "type": "cta"}]
    assert {loc.locale for loc in en.page.locales.all()} == {"en-ca", "fr-ca"}
    assert str(fr) == "pricing (fr-ca)" and str(first) == "pricing (en-ca) v1"


def test_slug_unique_per_locale_and_one_row_per_language() -> None:
    _locale("pricing", "en-ca", "pricing")
    _locale("pricing-fr-test", "fr-ca", "pricing")  # same slug, other language: fine
    with transaction.atomic(), pytest.raises(IntegrityError):
        _locale("other", "en-ca", "pricing")
    with transaction.atomic(), pytest.raises(IntegrityError):
        _locale("pricing", "en-ca", "pricing-again")
    with transaction.atomic(), pytest.raises(IntegrityError):
        _locale("bad", "en-ca", "Not A Slug")
    with transaction.atomic(), pytest.raises(IntegrityError):
        _locale("bad2", "de-de", "preise")


def test_status_rules_at_the_database() -> None:
    loc = _locale()
    with transaction.atomic(), pytest.raises(IntegrityError):
        PageLocale.objects.filter(pk=loc.pk).update(status=ContentStatus.SCHEDULED)
    with transaction.atomic(), pytest.raises(IntegrityError):
        PageLocale.objects.filter(pk=loc.pk).update(
            status=ContentStatus.PUBLISHED, published_at=timezone.now()
        )
    revision = PageRevision.objects.create(page_locale=loc, number=1, title="Pricing")
    PageLocale.objects.filter(pk=loc.pk).update(
        status=ContentStatus.PUBLISHED, published_revision=revision, published_at=timezone.now()
    )
    with transaction.atomic(), pytest.raises(IntegrityError):
        PageRevision.objects.create(page_locale=loc, number=1, title="Duplicate number")


def test_revisions_are_append_only_in_the_model_and_the_database() -> None:
    revision = PageRevision.objects.create(page_locale=_locale(), number=1, title="Pricing")
    revision.title = "Changed"
    with pytest.raises(RevisionAppendOnly):
        revision.save()
    with pytest.raises(RevisionAppendOnly):
        revision.delete()
    with transaction.atomic(), pytest.raises(ProgrammingError, match="Cannot update or delete"):
        PageRevision.objects.filter(pk=revision.pk).update(title="Changed")
    with transaction.atomic(), pytest.raises(ProgrammingError, match="Cannot update or delete"):
        PageRevision.objects.filter(pk=revision.pk).delete()
    assert PageRevision.objects.get(pk=revision.pk).title == "Pricing"


def test_media_alt_text_required() -> None:
    asset = _media(alt_text_fr="L'éditeur de factures")
    assert asset.alt_text("fr-ca") == "L'éditeur de factures"
    assert _media(file_key="cms/x/2.png").alt_text("fr-ca") == "The invoice editor on a laptop"
    with transaction.atomic(), pytest.raises(IntegrityError):
        _media(file_key="cms/x/3.png", alt_text_en="   ")
    with transaction.atomic(), pytest.raises(IntegrityError):
        _media(file_key="cms/x/4.png", width=0)


def test_blog_and_faq() -> None:
    cover = _media()
    post = BlogPost.objects.create(
        locale="en-ca",
        slug="gst-quarterly",
        title="Quarterly GST/HST",
        body="<p>Hi</p>",
        cover=cover,
    )
    BlogPost.objects.create(
        translation_key=post.translation_key,
        locale="fr-ca",
        slug="tps-trimestrielle",
        title="TPS/TVH trimestrielle",
        body="<p>Bonjour</p>",
    )
    with transaction.atomic(), pytest.raises(IntegrityError):
        BlogPost.objects.create(locale="en-ca", slug="gst-quarterly", title="Again", body="x")
    with transaction.atomic(), pytest.raises(IntegrityError):
        BlogPost.objects.create(
            locale="en-ca", slug="sched", title="Later", body="x", status=ContentStatus.SCHEDULED
        )
    BlogPost.objects.create(
        locale="en-ca",
        slug="sched",
        title="Later",
        body="x",
        status=ContentStatus.SCHEDULED,
        publish_at=timezone.now() + dt.timedelta(days=1),
    )
    first = FAQItem.objects.create(
        locale="en-ca", topic="pricing", question="Do accountants pay?", answer="<p>No.</p>"
    )
    FAQItem.objects.create(
        locale="en-ca", topic="pricing", question="Can I switch?", answer="<p>Yes.</p>", position=2
    )
    with transaction.atomic(), pytest.raises(IntegrityError):
        FAQItem.objects.create(
            translation_key=first.translation_key,
            locale="en-ca",
            topic="pricing",
            question="Dup",
            answer="x",
        )
    assert [f.question for f in FAQItem.objects.filter(topic="pricing")] == [
        "Do accountants pay?",
        "Can I switch?",
    ]
