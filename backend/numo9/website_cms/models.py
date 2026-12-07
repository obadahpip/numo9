"""Website CMS models (Q-03-T02) — platform data, not organisation-owned.

- ``Page`` — a page of the public website as a site object (internal ``key``, ``kind``); it exists
  once whatever its languages.
- ``PageLocale`` — one language of a page (``en-ca`` / ``fr-ca``): its ``slug`` (unique per
  locale), ``status`` (draft / scheduled / published / archived), ``publish_at`` for a scheduled
  publication, ``latest_revision`` (what editors and the preview see) and ``published_revision``
  (what the public content API serves). Saving never changes what the public sees; only
  publishing moves ``published_revision``. Translations (X-03-T01): the ``Page`` is the
  translation group — its ``PageLocale`` rows are the linked language versions, each with its own
  localised slug and status — and ``translated_from`` records the other-language revision a
  translation was written from, so a translation whose source changed since shows as outdated
  (``services.translation_status``). A language is never copied from another one.
- ``PageRevision`` — one saved version of a page locale: ``number`` 1, 2, 3… per locale, title,
  SEO title / description and the ordered typed ``blocks`` (``blocks.py``). **Append-only**: a
  ``django-pgtrigger`` trigger refuses every UPDATE and DELETE; a rollback writes a new revision
  that names the one it restores (``restored_from``).
- ``BlogPost`` — an article in one locale (the locales of the same article share a
  ``translation_key``); sanitised rich-text body.
- ``FAQItem`` — one question and answer in one locale, grouped by ``topic`` and ordered by
  ``position``; read by FAQ blocks with ``source: topic``.
- ``MediaAsset`` — one image of the media library in object storage (A-06 buckets, ``cms/`` key
  prefix): English alt text required (database check), French alt text, renditions.

None of these hold an organisation's data: they are on the tenancy allow-list (PLATFORM_MODELS).
"""

from __future__ import annotations

import uuid
from typing import Any, ClassVar

import pgtrigger
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.accounts.models import Locale


class PageKind(models.TextChoices):
    STANDARD = "standard", _("Standard page")
    PRODUCT = "product", _("Product page")
    LEGAL = "legal", _("Legal page")
    LANDING = "landing", _("Landing page")


class ContentStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    SCHEDULED = "scheduled", _("Scheduled")
    PUBLISHED = "published", _("Published")
    ARCHIVED = "archived", _("Archived")


SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


class Page(models.Model):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    key = models.SlugField(
        _("key"),
        max_length=80,
        unique=True,
        help_text=_("Internal name, the same in every language (home, pricing, legal-privacy)."),
    )
    kind = models.CharField(
        _("kind"), max_length=16, choices=PageKind.choices, default=PageKind.STANDARD
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("created by"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        ordering = ("key",)
        verbose_name = _("website page")
        verbose_name_plural = _("website pages")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=PageKind.values), name="cms_page_kind_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(key__regex=SLUG_PATTERN), name="cms_page_key_format"
            ),
        ]

    def __str__(self) -> str:
        return self.key


class PageLocale(models.Model):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    page = models.ForeignKey(
        Page, verbose_name=_("page"), on_delete=models.PROTECT, related_name="locales"
    )
    locale = models.CharField(_("language"), max_length=5, choices=Locale.choices)
    slug = models.SlugField(
        _("address"),
        max_length=120,
        help_text=_(
            "The page's address after the language: /en-ca/<address>. Unique per language."
        ),
    )
    status = models.CharField(
        _("status"), max_length=16, choices=ContentStatus.choices, default=ContentStatus.DRAFT
    )
    publish_at = models.DateTimeField(_("publish at"), null=True, blank=True)
    published_at = models.DateTimeField(_("published at"), null=True, blank=True)
    latest_revision = models.ForeignKey(
        "PageRevision",
        verbose_name=_("latest revision"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    published_revision = models.ForeignKey(
        "PageRevision",
        verbose_name=_("published revision"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    translated_from = models.ForeignKey(
        "PageRevision",
        verbose_name=_("translated from"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        help_text=_("The version in the other language this translation was written from."),
    )
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("updated by"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        ordering = ("page__key", "locale")
        verbose_name = _("page language")
        verbose_name_plural = _("page languages")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("page", "locale"), name="cms_page_locale_unique"),
            models.UniqueConstraint(fields=("locale", "slug"), name="cms_page_slug_per_locale"),
            models.CheckConstraint(
                condition=models.Q(locale__in=Locale.values), name="cms_page_locale_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ContentStatus.values),
                name="cms_page_locale_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(slug__regex=SLUG_PATTERN), name="cms_page_locale_slug_format"
            ),
            # A scheduled page knows when; a published page knows what is live.
            models.CheckConstraint(
                condition=~models.Q(status=ContentStatus.SCHEDULED)
                | models.Q(publish_at__isnull=False),
                name="cms_page_locale_scheduled_has_time",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=ContentStatus.PUBLISHED)
                | models.Q(published_revision__isnull=False, published_at__isnull=False),
                name="cms_page_locale_published_has_revision",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # The scheduler's query: scheduled locales due by now.
            models.Index(
                fields=("publish_at",),
                condition=models.Q(status="scheduled"),
                name="cms_page_locale_due_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.page.key} ({self.locale})"

    @property
    def has_unpublished_changes(self) -> bool:
        return self.latest_revision_id != self.published_revision_id


class RevisionAppendOnly(Exception):
    """A saved page revision can't be changed or deleted: save a new one (or roll back)."""


class PageRevision(models.Model):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    page_locale = models.ForeignKey(
        PageLocale,
        verbose_name=_("page language"),
        on_delete=models.PROTECT,
        related_name="revisions",
    )
    number = models.PositiveIntegerField(_("version"))
    title = models.CharField(_("title"), max_length=120)
    meta_title = models.CharField(
        _("search title"),
        max_length=70,
        blank=True,
        help_text=_("Shown by search engines; the title when empty. 70 characters at most."),
    )
    meta_description = models.CharField(
        _("search description"),
        max_length=300,
        blank=True,
        help_text=_("One or two sentences shown under the title in search results."),
    )
    blocks = models.JSONField(_("blocks"), default=list, blank=True)
    note = models.CharField(_("note"), max_length=200, blank=True)
    restored_from = models.ForeignKey(
        "self",
        verbose_name=_("restored from"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(_("saved at"), auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("saved by"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        ordering = ("page_locale", "-number")
        verbose_name = _("page revision")
        verbose_name_plural = _("page revisions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("page_locale", "number"), name="cms_page_revision_number_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(number__gte=1), name="cms_page_revision_number_positive"
            ),
        ]
        triggers: ClassVar[list[Any]] = [
            # Append-only (Q-03-T02): a rollback is a new revision, never an edit or a delete.
            pgtrigger.Protect(name="append_only", operation=pgtrigger.Update | pgtrigger.Delete),
        ]

    def __str__(self) -> str:
        return f"{self.page_locale} v{self.number}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise RevisionAppendOnly(f"{self} is saved: revisions are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        raise RevisionAppendOnly(f"{self} can't be deleted: revisions are append-only.")

    def content(self) -> dict[str, Any]:
        """The fields a revision holds, as one dict (diff, rollback, export)."""
        return {
            "title": self.title,
            "meta_title": self.meta_title,
            "meta_description": self.meta_description,
            "blocks": self.blocks,
        }


class MediaAsset(models.Model):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    file_key = models.CharField(_("storage key"), max_length=500, unique=True, editable=False)
    filename = models.CharField(_("file name"), max_length=255)
    content_type = models.CharField(_("type"), max_length=100)
    size = models.PositiveBigIntegerField(_("size (bytes)"))
    sha256 = models.CharField(_("SHA-256"), max_length=64)
    width = models.PositiveIntegerField(_("width (px)"))
    height = models.PositiveIntegerField(_("height (px)"))
    alt_text_en = models.CharField(
        _("alt text (English)"),
        max_length=250,
        help_text=_("What the image shows, for people using a screen reader. Required."),
    )
    alt_text_fr = models.CharField(_("alt text (French)"), max_length=250, blank=True)
    renditions = models.JSONField(
        _("renditions"),
        default=dict,
        blank=True,
        help_text=_('Resized copies by width: {"640": {"key": ..., "height": ...}}.'),
    )
    created_at = models.DateTimeField(_("uploaded at"), auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("uploaded by"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    archived_at = models.DateTimeField(_("archived at"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = _("media asset")
        verbose_name_plural = _("media library")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            # Q-03-T10 rule at the database: an image without alt text is refused.
            models.CheckConstraint(
                condition=models.Q(alt_text_en__regex=r"\S"), name="cms_media_alt_text_required"
            ),
            models.CheckConstraint(
                condition=models.Q(width__gte=1, height__gte=1), name="cms_media_dimensions"
            ),
        ]

    def __str__(self) -> str:
        return self.filename

    def alt_text(self, locale: str) -> str:
        if locale == Locale.FR_CA and self.alt_text_fr.strip():
            return self.alt_text_fr
        return self.alt_text_en


class BlogPost(models.Model):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    translation_key = models.UUIDField(
        _("translation key"),
        default=uuid.uuid4,
        help_text=_("Shared by the English and French versions of the same article."),
    )
    locale = models.CharField(_("language"), max_length=5, choices=Locale.choices)
    slug = models.SlugField(_("address"), max_length=120)
    title = models.CharField(_("title"), max_length=160)
    excerpt = models.CharField(_("summary"), max_length=300, blank=True)
    body = models.TextField(_("article"), help_text=_("Formatted text; sanitised on save."))
    cover = models.ForeignKey(
        MediaAsset,
        verbose_name=_("cover image"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    author_name = models.CharField(_("author"), max_length=120, blank=True)
    topic = models.SlugField(_("topic"), max_length=50, blank=True)
    meta_description = models.CharField(_("search description"), max_length=300, blank=True)
    status = models.CharField(
        _("status"), max_length=16, choices=ContentStatus.choices, default=ContentStatus.DRAFT
    )
    publish_at = models.DateTimeField(_("publish at"), null=True, blank=True)
    published_at = models.DateTimeField(_("published at"), null=True, blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("created by"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        ordering = ("-published_at", "-created_at")
        verbose_name = _("blog post")
        verbose_name_plural = _("blog posts")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("locale", "slug"), name="cms_blog_slug_per_locale"),
            models.UniqueConstraint(
                fields=("translation_key", "locale"), name="cms_blog_translation_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(locale__in=Locale.values), name="cms_blog_locale_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ContentStatus.values), name="cms_blog_status_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(slug__regex=SLUG_PATTERN), name="cms_blog_slug_format"
            ),
            models.CheckConstraint(
                condition=~models.Q(status=ContentStatus.SCHEDULED)
                | models.Q(publish_at__isnull=False),
                name="cms_blog_scheduled_has_time",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=ContentStatus.PUBLISHED)
                | models.Q(published_at__isnull=False),
                name="cms_blog_published_has_time",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.locale})"


class FAQItem(models.Model):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    translation_key = models.UUIDField(
        _("translation key"),
        default=uuid.uuid4,
        help_text=_("Shared by the English and French versions of the same question."),
    )
    locale = models.CharField(_("language"), max_length=5, choices=Locale.choices)
    topic = models.SlugField(_("topic"), max_length=50, help_text=_("pricing, payroll, security…"))
    question = models.CharField(_("question"), max_length=200)
    answer = models.TextField(_("answer"), help_text=_("Formatted text; sanitised on save."))
    position = models.PositiveIntegerField(_("order"), default=0)
    status = models.CharField(
        _("status"), max_length=16, choices=ContentStatus.choices, default=ContentStatus.DRAFT
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("locale", "topic", "position", "id")
        verbose_name = _("FAQ item")
        verbose_name_plural = _("FAQ items")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("translation_key", "locale"), name="cms_faq_translation_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(locale__in=Locale.values), name="cms_faq_locale_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ContentStatus.values), name="cms_faq_status_valid"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("locale", "topic", "position"), name="cms_faq_topic_idx"),
        ]

    def __str__(self) -> str:
        return self.question
