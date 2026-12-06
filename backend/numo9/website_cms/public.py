"""Public content API of the website CMS (Q-03-T07), under ``/api/public/v1/cms/``.

What the public website (Next.js ISR, Q-01) reads — anyone, no session, **published content only**:

- ``GET pages/<locale>/`` — the published pages of a language (key, slug, title, kind,
  published_at, alternates): the website's routes and the sitemap (Q-04);
- ``GET pages/<locale>/<slug>/`` — one published page: title, search title / description, the
  ordered typed blocks of its **published revision** (never a draft or a later unpublished save),
  ``alternates`` (the same page's address in the other language, when published), ``media`` (alt
  text in the page's language and size of every image the blocks use) and ``faq_topics`` (the
  published FAQ items of every topic an FAQ block reads);
- ``GET blog/<locale>/?page=&topic=`` — published articles, newest first, 12 per page;
- ``GET blog/<locale>/<slug>/`` — one published article with its body and alternates;
- ``GET faq/<locale>/?topic=`` — published FAQ items in order.

``<locale>`` is ``en-ca`` or ``fr-ca`` (``en-CA`` is accepted). Answers are cached on the server
for 60 seconds and made stale at once by any content change (``cache.py``); responses say
``Cache-Control: public, max-age=60``. A draft, scheduled-but-never-published, archived or unknown
page answers **404** ``cms.page.not_found`` — the same for every case, so the API never tells
that an unpublished page exists.
"""

from __future__ import annotations

from typing import Any

from django.db.models import Q
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import Locale
from numo9.catalogue.drf import CORE, requires_feature
from numo9.i18n.errors import api_error
from numo9.rbac.drf import PUBLIC, requires_permission

from . import errors
from .cache import MAX_AGE, cached
from .models import BlogPost, ContentStatus, FAQItem, MediaAsset, PageLocale, PageRevision
from .validation import media_ids

BLOG_PAGE_SIZE = 12
LIVE_PAGE = Q(status__in=(ContentStatus.PUBLISHED, ContentStatus.SCHEDULED)) & Q(
    published_revision__isnull=False
)


def _locale(value: str) -> str:
    locale = value.lower()
    if locale not in Locale.values:
        raise api_error(errors.PAGE_NOT_FOUND)
    return locale


def _answer(body: Any) -> Response:
    response = Response(body)
    response["Cache-Control"] = f"public, max-age={MAX_AGE}"
    return response


def media_entry(asset: MediaAsset, locale: str) -> dict[str, Any]:
    """What the website needs to show an image (the address comes with the media library)."""
    return {
        "id": str(asset.public_id),
        "alt": asset.alt_text(locale),
        "width": asset.width,
        "height": asset.height,
        "content_type": asset.content_type,
    }


#: Builds the public address of a media asset (Q-03-T10 registers the media endpoint's).
MEDIA_URL_BUILDERS: list[Any] = []


def _media(asset: MediaAsset, locale: str) -> dict[str, Any]:
    entry = media_entry(asset, locale)
    for build in MEDIA_URL_BUILDERS:
        entry.update(build(asset))
    return entry


def _media_map(blocks: list[dict[str, Any]], locale: str) -> dict[str, Any]:
    wanted = media_ids(blocks)
    if not wanted:
        return {}
    assets = MediaAsset.objects.filter(public_id__in=wanted, archived_at__isnull=True)
    return {str(a.public_id): _media(a, locale) for a in assets}


def faq_items(locale: str, topic: str | None = None) -> list[dict[str, Any]]:
    rows = FAQItem.objects.filter(locale=locale, status=ContentStatus.PUBLISHED)
    if topic:
        rows = rows.filter(topic=topic)
    return [
        {"topic": f.topic, "question": f.question, "answer": f.answer, "position": f.position}
        for f in rows.order_by("topic", "position", "id")
    ]


def _faq_topics(blocks: list[dict[str, Any]], locale: str) -> dict[str, Any]:
    topics = {
        b["data"]["topic"]
        for b in blocks
        if b["type"] == "faq" and b["data"].get("source") == "topic" and b["data"].get("topic")
    }
    return {topic: faq_items(locale, topic) for topic in sorted(topics)}


def _alternates(page_locale: PageLocale) -> list[dict[str, str]]:
    others = PageLocale.objects.filter(LIVE_PAGE, page_id=page_locale.page_id).exclude(
        pk=page_locale.pk
    )
    return [{"locale": o.locale, "slug": o.slug} for o in others.order_by("locale")]


def page_body(page_locale: PageLocale, revision: PageRevision | None = None) -> dict[str, Any]:
    """The public answer of a page language: its published revision (or ``revision``)."""
    revision = revision or page_locale.published_revision
    if revision is None:  # pragma: no cover — LIVE_PAGE filters these out
        raise api_error(errors.PAGE_NOT_FOUND)
    return {
        "key": page_locale.page.key,
        "kind": page_locale.page.kind,
        "locale": page_locale.locale,
        "slug": page_locale.slug,
        "title": revision.title,
        "meta_title": revision.meta_title or revision.title,
        "meta_description": revision.meta_description,
        "blocks": revision.blocks,
        "version": revision.number,
        "published_at": page_locale.published_at.isoformat() if page_locale.published_at else None,
        "alternates": _alternates(page_locale),
        "media": _media_map(revision.blocks, page_locale.locale),
        "faq_topics": _faq_topics(revision.blocks, page_locale.locale),
    }


def published_page(locale: str, slug: str) -> dict[str, Any] | None:
    found = (
        PageLocale.objects.filter(LIVE_PAGE, locale=locale, slug=slug)
        .select_related("page", "published_revision")
        .first()
    )
    return page_body(found) if found else None


# ---- serializers (OpenAPI documentation of the answers) -------------------------------------


class AlternateSerializer(serializers.Serializer[Any]):
    locale = serializers.CharField()
    slug = serializers.CharField()


class PageSummarySerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    kind = serializers.CharField()
    slug = serializers.CharField()
    title = serializers.CharField()
    published_at = serializers.DateTimeField()
    alternates = AlternateSerializer(many=True)


class PageSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    kind = serializers.CharField()
    locale = serializers.CharField()
    slug = serializers.CharField()
    title = serializers.CharField()
    meta_title = serializers.CharField(help_text="The search title, or the title when empty.")
    meta_description = serializers.CharField()
    blocks = serializers.ListField(
        child=serializers.DictField(), help_text="Typed blocks: backend/numo9/website_cms/schemas/"
    )
    version = serializers.IntegerField(help_text="Number of the published revision.")
    published_at = serializers.DateTimeField()
    alternates = AlternateSerializer(many=True)
    media = serializers.DictField(help_text="Images used by the blocks, by public id.")
    faq_topics = serializers.DictField(help_text="Published FAQ items of the topics used.")


class PostSummarySerializer(serializers.Serializer[Any]):
    slug = serializers.CharField()
    title = serializers.CharField()
    excerpt = serializers.CharField()
    author_name = serializers.CharField()
    topic = serializers.CharField()
    published_at = serializers.DateTimeField()
    cover = serializers.DictField(allow_null=True)


class PostPageSerializer(serializers.Serializer[Any]):
    count = serializers.IntegerField()
    page = serializers.IntegerField()
    pages = serializers.IntegerField()
    results = PostSummarySerializer(many=True)


class PostSerializer(PostSummarySerializer):
    locale = serializers.CharField()
    body = serializers.CharField(help_text="Sanitised HTML.")
    meta_description = serializers.CharField()
    alternates = AlternateSerializer(many=True)


class FAQItemSerializer(serializers.Serializer[Any]):
    topic = serializers.CharField()
    question = serializers.CharField()
    answer = serializers.CharField(help_text="Sanitised HTML.")
    position = serializers.IntegerField()


# ---- views ------------------------------------------------------------------------------------


class _PublicView(APIView):
    authentication_classes: list[type] = []  # the same answer for everyone; no session needed


class PublicPageListView(_PublicView):
    @requires_permission(PUBLIC)
    @requires_feature(CORE)  # the public website content: no organisation, no product
    @extend_schema(
        operation_id="public_cms_pages",
        summary="Website: published pages of a language (cached 60 s)",
        responses=PageSummarySerializer(many=True),
        auth=[],
    )
    def get(self, request: Request, locale: str) -> Response:
        code = _locale(locale)

        def build() -> list[dict[str, Any]]:
            rows = (
                PageLocale.objects.filter(LIVE_PAGE, locale=code)
                .select_related("page", "published_revision")
                .order_by("page__key")
            )
            return [
                {
                    "key": r.page.key,
                    "kind": r.page.kind,
                    "slug": r.slug,
                    "title": r.published_revision.title if r.published_revision else "",
                    "published_at": r.published_at.isoformat() if r.published_at else None,
                    "alternates": _alternates(r),
                }
                for r in rows
            ]

        return _answer(cached(f"pages:{code}", build))


class PublicPageView(_PublicView):
    @requires_permission(PUBLIC)
    @requires_feature(CORE)  # the public website content: no organisation, no product
    @extend_schema(
        operation_id="public_cms_page",
        summary="Website: one published page with its blocks (cached 60 s)",
        responses=PageSerializer,
        auth=[],
    )
    def get(self, request: Request, locale: str, slug: str) -> Response:
        code = _locale(locale)
        body = cached(f"page:{code}:{slug}", lambda: published_page(code, slug) or {})
        if not body:
            raise api_error(errors.PAGE_NOT_FOUND)
        return _answer(body)


def _cover(post: BlogPost) -> dict[str, Any] | None:
    if post.cover is None or post.cover.archived_at is not None:
        return None
    return _media(post.cover, post.locale)


def _post_summary(post: BlogPost) -> dict[str, Any]:
    return {
        "slug": post.slug,
        "title": post.title,
        "excerpt": post.excerpt,
        "author_name": post.author_name,
        "topic": post.topic,
        "published_at": post.published_at.isoformat() if post.published_at else None,
        "cover": _cover(post),
    }


class PublicBlogListView(_PublicView):
    @requires_permission(PUBLIC)
    @requires_feature(CORE)  # the public website content: no organisation, no product
    @extend_schema(
        operation_id="public_cms_blog",
        summary="Website: published blog articles, newest first (cached 60 s)",
        parameters=[
            OpenApiParameter("page", OpenApiTypes.INT, description="1, 2, …"),
            OpenApiParameter("topic", OpenApiTypes.STR),
        ],
        responses=PostPageSerializer,
        auth=[],
    )
    def get(self, request: Request, locale: str) -> Response:
        code = _locale(locale)
        page_text = request.query_params.get("page", "1")
        page = int(page_text) if page_text.isdigit() and int(page_text) > 0 else 1
        topic = request.query_params.get("topic", "")[:50]

        def build() -> dict[str, Any]:
            rows = BlogPost.objects.filter(
                locale=code, status=ContentStatus.PUBLISHED
            ).select_related("cover")
            if topic:
                rows = rows.filter(topic=topic)
            count = rows.count()
            start = (page - 1) * BLOG_PAGE_SIZE
            ordered = rows.order_by("-published_at", "-id")[start : start + BLOG_PAGE_SIZE]
            return {
                "count": count,
                "page": page,
                "pages": max(1, -(-count // BLOG_PAGE_SIZE)),
                "results": [_post_summary(p) for p in ordered],
            }

        return _answer(cached(f"blog:{code}:{topic}:{page}", build))


class PublicBlogPostView(_PublicView):
    @requires_permission(PUBLIC)
    @requires_feature(CORE)  # the public website content: no organisation, no product
    @extend_schema(
        operation_id="public_cms_blog_post",
        summary="Website: one published blog article (cached 60 s)",
        responses=PostSerializer,
        auth=[],
    )
    def get(self, request: Request, locale: str, slug: str) -> Response:
        code = _locale(locale)

        def build() -> dict[str, Any]:
            post = (
                BlogPost.objects.filter(locale=code, slug=slug, status=ContentStatus.PUBLISHED)
                .select_related("cover")
                .first()
            )
            if post is None:
                return {}
            others = BlogPost.objects.filter(
                translation_key=post.translation_key, status=ContentStatus.PUBLISHED
            ).exclude(pk=post.pk)
            return {
                **_post_summary(post),
                "locale": post.locale,
                "body": post.body,
                "meta_description": post.meta_description or post.excerpt,
                "alternates": [{"locale": o.locale, "slug": o.slug} for o in others],
            }

        body = cached(f"post:{code}:{slug}", build)
        if not body:
            raise api_error(errors.POST_NOT_FOUND)
        return _answer(body)


class PublicFaqView(_PublicView):
    @requires_permission(PUBLIC)
    @requires_feature(CORE)  # the public website content: no organisation, no product
    @extend_schema(
        operation_id="public_cms_faq",
        summary="Website: published FAQ items in order (cached 60 s)",
        parameters=[OpenApiParameter("topic", OpenApiTypes.STR)],
        responses=FAQItemSerializer(many=True),
        auth=[],
    )
    def get(self, request: Request, locale: str) -> Response:
        code = _locale(locale)
        topic = request.query_params.get("topic", "")[:50]
        return _answer(cached(f"faq:{code}:{topic}", lambda: faq_items(code, topic or None)))
