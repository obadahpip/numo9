"""Server cache of the public content API (Q-03-T07).

Every public answer is cached under a key that includes the CMS **generation** — a counter bumped
after commit whenever content that the public may see changes (a page language, a blog post, an
FAQ item or a media asset saved; publish, schedule, unpublish). Bumping the generation makes every
cached answer stale at once, so a publication is never hidden by the server cache; browsers and
CDNs may keep an answer ``MAX_AGE`` seconds (``Cache-Control: public, max-age=60``) and the website
revalidates on publish (Q-03-T09).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_save

MAX_AGE = 60  # seconds: browsers, CDNs and the server copy
GENERATION_KEY = "cms:public:generation"


def generation() -> int:
    value = cache.get(GENERATION_KEY)
    if value is None:
        cache.add(GENERATION_KEY, 1, None)
        value = cache.get(GENERATION_KEY, 1)
    return int(value)


def bump() -> None:
    """Make every cached public answer stale (now and again after commit)."""

    def run() -> None:
        try:
            cache.incr(GENERATION_KEY)
        except ValueError:  # not set yet (or evicted)
            cache.set(GENERATION_KEY, 2, None)

    run()
    transaction.on_commit(run)


def cached[T](key: str, build: Callable[[], T]) -> T:
    """The cached answer for ``key`` in the current generation, built once per ``MAX_AGE``."""
    full = f"cms:public:{generation()}:{key}"
    hit: Any = cache.get(full)
    if hit is not None:
        return hit  # type: ignore[no-any-return]
    value = build()
    cache.set(full, value, MAX_AGE)
    return value


def _on_save(sender: Any, **kwargs: Any) -> None:
    bump()


def connect() -> None:
    from .models import BlogPost, FAQItem, MediaAsset, PageLocale

    for model in (PageLocale, BlogPost, FAQItem, MediaAsset):
        post_save.connect(_on_save, sender=model, dispatch_uid=f"cms-cache-{model.__name__}")
