"""CMS content as JSON (Q-03-T12): ``cms_export`` and ``cms_import``.

The format (``numo9-cms`` version 1) holds what an editor writes, never ids or timestamps of one
database, so a file moves between environments (dev → staging → production) and back unchanged::

    {"format": "numo9-cms", "version": 1,
     "pages": [{"key": "home", "kind": "standard",
                "locales": [{"locale": "en-ca", "slug": "home", "title": "…", "meta_title": "",
                             "meta_description": "…", "blocks": [...], "published": true}]}],
     "faq":  [{"translation_key": "…", "locale": "en-ca", "topic": "pricing", "question": "…",
               "answer": "<p>…</p>", "position": 1, "status": "published"}],
     "blog": [{"translation_key": "…", "locale": "en-ca", "slug": "…", "title": "…", …,
               "status": "published", "published_at": "2026-12-01T14:00:00+00:00"}],
     "media": [{"id": "…", "filename": "…", "alt_text_en": "…", "alt_text_fr": "…"}]}

- A page language exports its **latest** revision and ``published`` = that revision is the one on
  the site. Lists are sorted (pages by key, languages by locale, FAQ / blog by language, topic or
  address) so an export of the same content is byte-for-byte the same.
- ``import_data`` goes through the editing services: blocks validated and sanitised, a revision
  written only when the content differs from the latest one (importing the same file twice
  changes nothing), published when the file says so. FAQ items and blog posts are matched by
  ``translation_key`` + language. Images are not carried (binary): ``media`` lists the ones the
  content uses, and blocks referencing an image missing from the target library are refused.
- Everything is imported in one transaction: one invalid page and nothing is changed.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from django.utils.dateparse import parse_datetime

from . import services
from .errors import CmsError
from .models import BlogPost, ContentStatus, FAQItem, MediaAsset, Page, PageLocale
from .sanitise import sanitise_html
from .validation import ContentInvalid, media_ids

FORMAT = "numo9-cms"
VERSION = 1


class ImportRefused(Exception):
    """The file isn't a numo9-cms export, or a page in it is invalid (nothing imported)."""


def _locale_entry(loc: PageLocale) -> dict[str, Any] | None:
    revision = loc.latest_revision
    if revision is None:
        return None
    return {
        "locale": loc.locale,
        "slug": loc.slug,
        "title": revision.title,
        "meta_title": revision.meta_title,
        "meta_description": revision.meta_description,
        "blocks": revision.blocks,
        "published": loc.published_revision_id == revision.pk,
    }


def export_data() -> dict[str, Any]:
    pages = []
    used_media: set[str] = set()
    for page in Page.objects.order_by("key").prefetch_related("locales__latest_revision"):
        locales = [
            entry
            for loc in sorted(page.locales.all(), key=lambda x: x.locale)
            if (entry := _locale_entry(loc)) is not None
        ]
        for entry in locales:
            used_media |= media_ids(entry["blocks"])
        pages.append({"key": page.key, "kind": page.kind, "locales": locales})
    faq = [
        {
            "translation_key": str(f.translation_key),
            "locale": f.locale,
            "topic": f.topic,
            "question": f.question,
            "answer": f.answer,
            "position": f.position,
            "status": f.status,
        }
        for f in FAQItem.objects.order_by("locale", "topic", "position", "translation_key")
    ]
    blog = []
    for post in BlogPost.objects.order_by("locale", "slug").select_related("cover"):
        if post.cover is not None:
            used_media.add(str(post.cover.public_id))
        blog.append(
            {
                "translation_key": str(post.translation_key),
                "locale": post.locale,
                "slug": post.slug,
                "title": post.title,
                "excerpt": post.excerpt,
                "body": post.body,
                "cover": str(post.cover.public_id) if post.cover else None,
                "author_name": post.author_name,
                "topic": post.topic,
                "meta_description": post.meta_description,
                "status": post.status,
                "publish_at": post.publish_at.isoformat() if post.publish_at else None,
                "published_at": post.published_at.isoformat() if post.published_at else None,
            }
        )
    media = [
        {
            "id": str(m.public_id),
            "filename": m.filename,
            "alt_text_en": m.alt_text_en,
            "alt_text_fr": m.alt_text_fr,
        }
        for m in MediaAsset.objects.filter(public_id__in=used_media).order_by("public_id")
    ]
    return {
        "format": FORMAT,
        "version": VERSION,
        "pages": pages,
        "faq": faq,
        "blog": blog,
        "media": media,
    }


@dataclass
class ImportReport:
    pages_created: int = 0
    revisions_saved: int = 0
    published: int = 0
    faq_written: int = 0
    blog_written: int = 0
    unchanged: int = 0
    problems: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"{self.pages_created} pages created, {self.revisions_saved} revisions saved, "
            f"{self.published} published, {self.faq_written} FAQ items, "
            f"{self.blog_written} blog posts written, {self.unchanged} unchanged"
        )


def _when(value: Any) -> dt.datetime | None:
    return parse_datetime(value) if isinstance(value, str) and value else None


def _import_page(entry: dict[str, Any], report: ImportReport, user: Any, note: str) -> None:
    page = Page.objects.filter(key=entry["key"]).first()
    if page is None:
        page = services.create_page(entry["key"], kind=entry.get("kind", "standard"), user=user)
        report.pages_created += 1
    for loc in entry.get("locales", []):
        current = services.locale_of(page, loc["locale"])
        latest = current.latest_revision if current else None
        wanted = {
            "title": loc["title"],
            "meta_title": loc.get("meta_title", ""),
            "meta_description": loc.get("meta_description", ""),
            "blocks": loc.get("blocks", []),
        }
        same = (
            latest is not None
            and current is not None
            and current.slug == loc["slug"]
            and latest.content() == wanted
        )
        if same and current is not None:
            page_locale = current
            report.unchanged += 1
        else:
            revision = services.save_revision(
                page, loc["locale"], slug=loc["slug"], note=note, user=user, **wanted
            )
            page_locale = PageLocale.objects.get(pk=revision.page_locale_id)
            report.revisions_saved += 1
        if loc.get("published") and page_locale.published_revision_id != (
            page_locale.latest_revision_id
        ):
            services.publish(page_locale, user=user)
            report.published += 1


def import_data(data: Any, *, user: Any = None, note: str = "Imported") -> ImportReport:
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ImportRefused("Not a numo9-cms export (format must be 'numo9-cms').")
    if data.get("version") != VERSION:
        raise ImportRefused(f"Unsupported numo9-cms version {data.get('version')!r}.")
    report = ImportReport()
    with transaction.atomic():
        for entry in data.get("pages", []):
            try:
                _import_page(entry, report, user, note)
            except ContentInvalid as invalid:
                raise ImportRefused(f"Page {entry.get('key')!r}: {invalid}") from None
            except CmsError as refused:
                raise ImportRefused(f"Page {entry.get('key')!r}: {refused.message}") from None
        for item in data.get("faq", []):
            FAQItem.objects.update_or_create(
                translation_key=item["translation_key"],
                locale=item["locale"],
                defaults={
                    "topic": item["topic"],
                    "question": item["question"],
                    "answer": sanitise_html(item["answer"]),
                    "position": item.get("position", 0),
                    "status": item.get("status", ContentStatus.DRAFT),
                },
            )
            report.faq_written += 1
        for post in data.get("blog", []):
            cover = (
                MediaAsset.objects.filter(public_id=post["cover"]).first()
                if post.get("cover")
                else None
            )
            if post.get("cover") and cover is None:
                raise ImportRefused(f"Blog post {post['slug']!r}: its cover image isn't here.")
            BlogPost.objects.update_or_create(
                translation_key=post["translation_key"],
                locale=post["locale"],
                defaults={
                    "slug": post["slug"],
                    "title": post["title"],
                    "excerpt": post.get("excerpt", ""),
                    "body": sanitise_html(post["body"]),
                    "cover": cover,
                    "author_name": post.get("author_name", ""),
                    "topic": post.get("topic", ""),
                    "meta_description": post.get("meta_description", ""),
                    "status": post.get("status", ContentStatus.DRAFT),
                    "publish_at": _when(post.get("publish_at")),
                    "published_at": _when(post.get("published_at")),
                },
            )
            report.blog_written += 1
    return report
