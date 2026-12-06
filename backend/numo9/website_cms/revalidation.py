"""On-publish revalidation webhook (Q-03-T09): published changes reach the website in seconds.

The website renders CMS pages with Next.js ISR — cached, re-fetched at most every 60 seconds —
and tags each fetch (``cms:page:<locale>:<slug>``, ``cms:pages:<locale>``, ``cms:blog:<locale>``,
``cms:post:<locale>:<slug>``, ``cms:faq:<locale>``, ``cms`` for everything). When what the public
sees changes, this module tells the website which tags to drop:

1. a hook (``services.ON_PUBLISH`` / ``ON_BLOG_CHANGE``, FAQ saves) queues the Celery task
   ``numo9.website_cms.revalidate`` after commit, with the tags;
2. the task POSTs ``{"tags": [...], "event": ..., "sent_at": ...}`` to
   ``NUMO9_CMS_REVALIDATE_URL`` (default ``<NUMO9_WEBSITE_URL>/api/cms/revalidate``), signed with
   HMAC-SHA256 in ``Numo9-Signature: t=<unix time>,v1=<hex of HMAC(secret, "<t>.<body>")>``
   (secret ``NUMO9_CMS_REVALIDATE_SECRET``, shared with the website);
3. the website's route checks the signature and a 5-minute time window and calls
   ``revalidateTag`` for each tag; the next visitor gets the new content.

Failures are retried with backoff (2, 4, 8, 16, 30, 30 s); should every attempt fail, ISR's own
60-second revalidation still brings the change within a minute. Without a secret (development)
nothing is sent.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from typing import Any

import requests
from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from numo9.jobs.queues import IO

from .models import BlogPost, PageLocale

logger = logging.getLogger("numo9.website_cms")

TASK_NAME = "numo9.website_cms.revalidate"
SIGNATURE_HEADER = "Numo9-Signature"
TIMEOUT_SECONDS = 5
MAX_RETRIES = 6
ALL = "cms"


def page_tags(page_locale: PageLocale) -> list[str]:
    return [f"cms:page:{page_locale.locale}:{page_locale.slug}", f"cms:pages:{page_locale.locale}"]


def blog_tags(post: BlogPost) -> list[str]:
    return [f"cms:post:{post.locale}:{post.slug}", f"cms:blog:{post.locale}"]


def faq_tags(locale: str) -> list[str]:
    # FAQ items also appear inside pages (FAQ blocks reading a topic): drop everything.
    return [f"cms:faq:{locale}", ALL]


def sign(body: bytes, secret: str, timestamp: int | None = None) -> str:
    moment = int(time.time()) if timestamp is None else timestamp
    digest = hmac.new(secret.encode(), f"{moment}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={moment},v1={digest}"


def endpoint() -> str:
    configured: str = getattr(settings, "NUMO9_CMS_REVALIDATE_URL", "")
    return configured or f"{settings.NUMO9_WEBSITE_URL.rstrip('/')}/api/cms/revalidate"


def send(tags: list[str], event: str) -> int:
    """POST the signed webhook; returns the HTTP status (raises on network errors / non-2xx)."""
    secret: str = getattr(settings, "NUMO9_CMS_REVALIDATE_SECRET", "")
    body = json.dumps(
        {"tags": tags, "event": event, "sent_at": timezone.now().isoformat()},
        separators=(",", ":"),
    ).encode()
    response = requests.post(
        endpoint(),
        data=body,
        headers={"Content-Type": "application/json", SIGNATURE_HEADER: sign(body, secret)},
        timeout=TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.status_code


@shared_task(bind=True, name=TASK_NAME, queue=IO, max_retries=MAX_RETRIES, acks_late=True)  # type: ignore[untyped-decorator]
def revalidate(self: Any, tags: list[str], event: str) -> int:
    try:
        return send(tags, event)
    except requests.RequestException as failure:
        logger.warning("cms.revalidate.failed %s %s: %s", event, tags, failure)
        raise self.retry(exc=failure, countdown=min(2 ** (self.request.retries + 1), 30)) from None


def queue(tags: list[str], event: str) -> None:
    """Queue the webhook after commit (nothing without a configured secret)."""
    if not getattr(settings, "NUMO9_CMS_REVALIDATE_SECRET", ""):
        logger.info("cms.revalidate.skipped (no NUMO9_CMS_REVALIDATE_SECRET) %s", tags)
        return
    unique = list(dict.fromkeys(tags))
    transaction.on_commit(lambda: revalidate.apply_async(args=[unique, event]))


def on_page(page_locale: PageLocale, event: str) -> None:
    queue(page_tags(page_locale), f"page.{event}")


def on_blog(post: BlogPost, event: str) -> None:
    queue(blog_tags(post), f"blog.{event}")


def on_faq_saved(sender: Any, instance: Any, **kwargs: Any) -> None:
    queue(faq_tags(instance.locale), "faq.changed")


def connect() -> None:
    from django.db.models.signals import post_save

    from . import services
    from .models import FAQItem

    if on_page not in services.ON_PUBLISH:
        services.ON_PUBLISH.append(on_page)
    if on_blog not in services.ON_BLOG_CHANGE:
        services.ON_BLOG_CHANGE.append(on_blog)
    post_save.connect(on_faq_saved, sender=FAQItem, dispatch_uid="cms-revalidate-faq")
