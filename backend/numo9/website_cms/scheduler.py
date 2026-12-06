"""Scheduled publishing of the website CMS (Q-03-T06).

Celery beat runs ``numo9.website_cms.publish_scheduled`` every minute (``CELERY_BEAT_SCHEDULE``;
the locked beat scheduler of A-08 runs each tick once). ``publish_due(now)`` publishes:

- every page language ``scheduled`` with ``publish_at <= now`` — its latest revision becomes the
  published one (``services.publish``, event ``scheduled_published``: the revalidation webhook
  follows, Q-03-T09);
- every blog post ``scheduled`` with ``publish_at <= now`` — status ``published``,
  ``published_at`` = the scheduled time.

Times are kept to the minute (``services.schedule`` drops seconds), so a page scheduled for 10:05
goes live with the 10:05 tick. Rows are claimed with ``SELECT … FOR UPDATE SKIP LOCKED``: a
second worker on the same tick finds nothing to do, and a page is never published twice.
"""

from __future__ import annotations

import datetime as dt
import logging

from django.db import transaction
from django.utils import timezone

from . import services
from .audit import log
from .models import BlogPost, ContentStatus, PageLocale

logger = logging.getLogger("numo9.website_cms")


def publish_due(now: dt.datetime | None = None) -> dict[str, int]:
    """Publish what is due at ``now``; returns the counts (pages, posts)."""
    moment = now or timezone.now()
    pages = posts = 0
    with transaction.atomic():
        due = list(
            PageLocale.objects.select_for_update(skip_locked=True)
            .filter(status=ContentStatus.SCHEDULED, publish_at__lte=moment)
            .order_by("publish_at", "pk")
        )
        for page_locale in due:
            services.publish(page_locale, event="scheduled_published")
            pages += 1
            logger.info("cms.page.scheduled_published %s", page_locale)
        for post in BlogPost.objects.select_for_update(skip_locked=True).filter(
            status=ContentStatus.SCHEDULED, publish_at__lte=moment
        ):
            post.status = ContentStatus.PUBLISHED
            post.published_at = post.publish_at
            post.save(update_fields=["status", "published_at", "updated_at"])
            log("cms.blog.published", post, meta={"scheduled": True})
            services.notify_blog(post, "published")
            posts += 1
    return {"pages": pages, "posts": posts}
