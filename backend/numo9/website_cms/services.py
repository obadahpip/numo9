"""Editing workflow of the website CMS (Q-03-T04): save, publish, schedule, unpublish.

Every change goes through these functions (the Django admin editor, rollback, ``cms_import``):

- ``save_revision`` — validates the blocks (``validation.clean_blocks``: sanitised, typed),
  writes the next ``PageRevision`` (1, 2, 3… per page language, under a row lock so two editors
  never get the same number) and points ``latest_revision`` at it. **Every save is a revision**,
  and saving never changes what the public sees;
- ``publish`` — the latest revision becomes ``published_revision`` (status ``published``);
- ``schedule`` / ``unschedule`` — status ``scheduled`` with ``publish_at`` in the future; the
  scheduler (Q-03-T06) publishes it at that minute. A page already on the site keeps serving its
  published revision while the next one waits;
- ``unpublish`` — status ``archived``: off the site, history kept.

Translations (X-03-T01): the ``Page`` groups its language versions. Each language is written and
published on its own — publishing (or scheduling) a language whose latest version has no blocks
is refused (``cms.page.body_required``): a French page needs French content, nothing is copied
from English. ``save_revision(translated_from=…)`` links a translation to the other-language
revision it was written from; ``translation_status`` lists every language with its status and
whether its source has changed since (outdated).

``on_change`` hooks (``ON_PUBLISH``) run after commit for anything that changes what the public
sees (the ISR revalidation webhook, Q-03-T09).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from . import errors
from .audit import log
from .errors import CmsError
from .models import BlogPost, ContentStatus, Page, PageKind, PageLocale, PageRevision
from .validation import clean_blocks

#: Called after commit with (page_locale, event) when what the public sees may have changed —
#: event is "published", "unpublished" or "scheduled_published" (Q-03-T09 revalidation).
ON_PUBLISH: list[Callable[[PageLocale, str], None]] = []
#: Called after commit with (blog_post, event) when a post goes on or off the site.
ON_BLOG_CHANGE: list[Callable[[BlogPost, str], None]] = []


def _after_commit(page_locale: PageLocale, event: str) -> None:
    def run() -> None:
        for hook in ON_PUBLISH:
            hook(page_locale, event)

    transaction.on_commit(run)


def notify_blog(post: BlogPost, event: str) -> None:
    """Run the ``ON_BLOG_CHANGE`` hooks after commit (post published, changed or withdrawn)."""

    def run() -> None:
        for hook in ON_BLOG_CHANGE:
            hook(post, event)

    transaction.on_commit(run)


def create_page(key: str, *, kind: str = PageKind.STANDARD, user: Any = None) -> Page:
    page = Page.objects.create(key=key, kind=kind, created_by=user)
    log("cms.page.created", page, user=user, meta={"kind": kind})
    return page


def _check_slug(page: Page, locale: str, slug: str) -> None:
    taken = PageLocale.objects.filter(locale=locale, slug=slug).exclude(page=page).exists()
    if taken:
        raise CmsError(errors.SLUG_TAKEN, slug=slug)


def locale_of(page: Page, locale: str) -> PageLocale | None:
    return page.locales.filter(locale=locale).first()


@transaction.atomic
def save_revision(
    page: Page,
    locale: str,
    *,
    slug: str,
    title: str,
    blocks: Any,
    meta_title: str = "",
    meta_description: str = "",
    note: str = "",
    user: Any = None,
    restored_from: PageRevision | None = None,
    translated_from: PageRevision | None = None,
) -> PageRevision:
    """Validate and store a new revision of the page in ``locale`` (created on first save).

    ``translated_from`` — the revision of the same page in another language this one translates;
    kept on the language version until a later save names another source.
    """
    if not title.strip():
        raise CmsError(errors.TITLE_REQUIRED)
    if translated_from is not None and (
        translated_from.page_locale.page_id != page.pk
        or translated_from.page_locale.locale == locale
    ):
        raise CmsError(errors.TRANSLATION_SOURCE_INVALID)
    cleaned = clean_blocks(blocks)  # ContentInvalid: nothing stored
    _check_slug(page, locale, slug)
    page_locale = PageLocale.objects.select_for_update().filter(page=page, locale=locale).first()
    if page_locale is None:
        try:
            with transaction.atomic():
                page_locale = PageLocale.objects.create(
                    page=page, locale=locale, slug=slug, updated_by=user
                )
        except IntegrityError:  # created meanwhile by another editor, or the slug was taken
            _check_slug(page, locale, slug)
            page_locale = PageLocale.objects.select_for_update().get(page=page, locale=locale)
    last = page_locale.revisions.aggregate(n=Max("number"))["n"] or 0
    revision = PageRevision.objects.create(
        page_locale=page_locale,
        number=last + 1,
        title=title.strip(),
        meta_title=meta_title.strip(),
        meta_description=meta_description.strip(),
        blocks=cleaned,
        note=note.strip()[:200],
        restored_from=restored_from,
        created_by=user,
    )
    page_locale.latest_revision = revision
    page_locale.slug = slug
    page_locale.updated_by = user
    if translated_from is not None:
        page_locale.translated_from = translated_from
    if page_locale.status == ContentStatus.ARCHIVED:
        page_locale.status = ContentStatus.DRAFT
    page_locale.save(
        update_fields=[
            "latest_revision",
            "slug",
            "updated_by",
            "status",
            "translated_from",
            "updated_at",
        ]
    )
    log(
        "cms.page.saved",
        page_locale,
        user=user,
        meta={
            "locale": locale,
            "version": revision.number,
            "note": revision.note,
            "restored_from": restored_from.number if restored_from else None,
            "translated_from": (
                [translated_from.page_locale.locale, translated_from.number]
                if translated_from
                else None
            ),
        },
    )
    return revision


def _locked(page_locale: PageLocale) -> PageLocale:
    return PageLocale.objects.select_for_update().get(pk=page_locale.pk)


def _check_publishable(page_locale: PageLocale) -> None:
    """A language goes on the site with its own content: a latest version with blocks."""
    revision = page_locale.latest_revision
    if revision is None:
        raise CmsError(errors.NOTHING_TO_PUBLISH)
    if not revision.blocks:
        raise CmsError(errors.BODY_REQUIRED)


def translation_status(page: Page) -> list[dict[str, Any]]:
    """Every language version of ``page``: address, status, live or not, and translation state.

    ``outdated`` is true when the version was translated from a revision of another language and
    that language has a newer revision since — the translator should look again.
    """
    rows = page.locales.select_related("latest_revision", "translated_from__page_locale")
    latest_by_locale = {row.locale: row.latest_revision for row in rows}
    out: list[dict[str, Any]] = []
    for row in rows.order_by("locale"):
        source = row.translated_from
        source_now = latest_by_locale.get(source.page_locale.locale) if source else None
        out.append(
            {
                "locale": row.locale,
                "slug": row.slug,
                "status": row.status,
                "live": row.published_revision_id is not None,
                "version": row.latest_revision.number if row.latest_revision else None,
                "translated_from": (
                    {"locale": source.page_locale.locale, "version": source.number}
                    if source
                    else None
                ),
                "outdated": bool(
                    source and source_now is not None and source_now.number > source.number
                ),
            }
        )
    return out


@transaction.atomic
def publish(page_locale: PageLocale, *, user: Any = None, event: str = "published") -> PageLocale:
    """Put the latest revision on the site now."""
    locked = _locked(page_locale)
    _check_publishable(locked)
    locked.published_revision_id = locked.latest_revision_id
    locked.published_at = timezone.now()
    locked.status = ContentStatus.PUBLISHED
    locked.publish_at = None
    locked.updated_by = user
    locked.save()
    log(
        "cms.page.published",
        locked,
        user=user,
        meta={
            "locale": locked.locale,
            "version": locked.published_revision.number if locked.published_revision else None,
            "scheduled": event == "scheduled_published",
        },
    )
    _after_commit(locked, event)
    return locked


@transaction.atomic
def schedule(page_locale: PageLocale, at: dt.datetime, *, user: Any = None) -> PageLocale:
    """Publish the latest revision at ``at`` (the scheduler runs every minute)."""
    locked = _locked(page_locale)
    _check_publishable(locked)
    at = at.replace(second=0, microsecond=0)  # the scheduler ticks every minute
    if at <= timezone.now():
        raise CmsError(errors.SCHEDULE_IN_PAST)
    locked.status = ContentStatus.SCHEDULED
    locked.publish_at = at
    locked.updated_by = user
    locked.save()
    log("cms.page.scheduled", locked, user=user, meta={"publish_at": at.isoformat()})
    return locked


@transaction.atomic
def unschedule(page_locale: PageLocale, *, user: Any = None) -> PageLocale:
    locked = _locked(page_locale)
    if locked.status != ContentStatus.SCHEDULED:
        raise CmsError(errors.NOT_SCHEDULED)
    locked.status = ContentStatus.PUBLISHED if locked.published_revision_id else ContentStatus.DRAFT
    locked.publish_at = None
    locked.updated_by = user
    locked.save()
    log("cms.page.unscheduled", locked, user=user)
    return locked


@transaction.atomic
def unpublish(page_locale: PageLocale, *, user: Any = None) -> PageLocale:
    """Take the page off the site (status archived); revisions stay."""
    locked = _locked(page_locale)
    if locked.published_revision_id is None:
        raise CmsError(errors.NOT_PUBLISHED)
    locked.status = ContentStatus.ARCHIVED
    locked.published_revision = None
    locked.published_at = None
    locked.publish_at = None
    locked.updated_by = user
    locked.save()
    log("cms.page.unpublished", locked, user=user)
    _after_commit(locked, "unpublished")
    return locked
