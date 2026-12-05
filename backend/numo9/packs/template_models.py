"""Engagement report templates (K-06-T03): Notice to Reader (legacy), Compilation (CSRS 4200)
and Review engagement reports, in Numo9's own wording, editable per practice.

``EngagementTemplate`` — one **version** of a template:

- ``type`` — ``ntr`` (the Notice to Reader variant kept for periods before CSRS 4200),
  ``compilation`` (compilation engagement report, CSRS 4200), ``review`` (review engagement
  report);
- ``scope`` — ``numo9`` (Numo9's default wording, the same for everyone: ``practice`` empty) or
  ``practice`` (a practice's own version, ``practice`` set) — exactly one, by a database check;
- ``language`` — ``en-ca`` / ``fr-ca`` (French wording arrives in Phase 6);
- ``version`` — 1, 2, 3… per owner, type and language; ``based_on`` — the version it was copied
  from (a practice's first draft starts from Numo9's wording);
- ``body`` — the text with **placeholders** ``{{ legal_name }}`` … (``numo9.packs.placeholders``,
  K-06-T05); paragraphs separated by blank lines;
- ``status`` — Draft → Published → Superseded. A **published version is immutable**: ``save()``
  raises ``TemplateImmutable`` except for the one transition publishing a newer version makes
  (Published → Superseded); ``delete()`` of a published or superseded version always raises. One
  published version per owner, type and language (partial unique constraint);
- ``review_status`` — Numo9's wording is ``pending_client_review`` until the client approves it
  (K-06-T04); a practice's own versions are its own responsibility (empty).

These are **platform models** (allow-listed in ``numo9.tenancy.checks``): Numo9's wording belongs
to no one and a practice's version to no organisation, so they can't be ``OrgOwnedModel``s; they
hold report wording, no organisation records. They are read and written only through the
engagement-templates API (K-06-T08), limited to Numo9's versions and the practices serving the
request's organisation.
"""

from __future__ import annotations

import uuid
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _


class TemplateImmutable(ValidationError):
    def __init__(self) -> None:
        super().__init__(
            _("A published engagement template can't be changed: edit it to start a new draft."),
            code="packs.template.immutable",
        )


class EngagementType(models.TextChoices):
    NTR = "ntr", _("Notice to Reader (legacy)")
    COMPILATION = "compilation", _("Compilation engagement report (CSRS 4200)")
    REVIEW = "review", _("Review engagement report")


class TemplateScope(models.TextChoices):
    NUMO9 = "numo9", _("Numo9")
    PRACTICE = "practice", _("Practice")


class TemplateStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    PUBLISHED = "published", _("Published")
    SUPERSEDED = "superseded", _("Superseded")


class ReviewStatus(models.TextChoices):
    NONE = "", _("Not applicable")
    PENDING = "pending_client_review", _("Pending client review")
    APPROVED = "approved", _("Approved by the client")


LANGUAGES = ("en-ca", "fr-ca")


class EngagementTemplate(models.Model):
    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    type = models.CharField(_("engagement type"), max_length=12, choices=EngagementType.choices)
    scope = models.CharField(_("level"), max_length=10, choices=TemplateScope.choices)
    practice = models.ForeignKey(
        "tenancy.Practice",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("practice"),
    )
    language = models.CharField(_("language"), max_length=5, default="en-ca")
    version = models.PositiveIntegerField(_("version"), default=1)
    name = models.CharField(_("name"), max_length=200)
    body = models.TextField(_("text"))
    status = models.CharField(
        _("status"), max_length=10, choices=TemplateStatus.choices, default=TemplateStatus.DRAFT
    )
    review_status = models.CharField(
        _("review"), max_length=24, choices=ReviewStatus.choices, default="", blank=True
    )
    based_on = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("based on"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)
    published_at = models.DateTimeField(_("published at"), null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("published by"),
    )

    class Meta:
        ordering = ("type", "language", "scope", "-version")
        verbose_name = _("engagement template")
        verbose_name_plural = _("engagement templates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=(
                    models.Q(scope=TemplateScope.NUMO9, practice__isnull=True)
                    | models.Q(scope=TemplateScope.PRACTICE, practice__isnull=False)
                ),
                name="packs_template_one_owner",
            ),
            models.CheckConstraint(
                condition=models.Q(type__in=EngagementType.values), name="packs_template_type"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=TemplateStatus.values),
                name="packs_template_status",
            ),
            models.CheckConstraint(
                condition=models.Q(language__in=LANGUAGES), name="packs_template_language"
            ),
            models.CheckConstraint(
                condition=models.Q(review_status__in=ReviewStatus.values),
                name="packs_template_review_status",
            ),
            models.UniqueConstraint(
                fields=("scope", "practice", "type", "language", "version"),
                nulls_distinct=False,
                name="packs_template_version_unique",
            ),
            models.UniqueConstraint(
                fields=("scope", "practice", "type", "language"),
                condition=models.Q(status="published"),
                nulls_distinct=False,
                name="packs_template_one_published",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} v{self.version}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None:
            stored = (
                EngagementTemplate._base_manager.filter(pk=self.pk)
                .values("status", "body", "name", "type", "language", "version", "practice_id")
                .first()
            )
            if stored is not None and stored["status"] != TemplateStatus.DRAFT:
                superseding = (
                    stored["status"] == TemplateStatus.PUBLISHED
                    and self.status == TemplateStatus.SUPERSEDED
                    and all(
                        stored[name] == getattr(self, name)
                        for name in ("body", "name", "type", "language", "version", "practice_id")
                    )
                )
                if not superseding:
                    raise TemplateImmutable()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        if self.status != TemplateStatus.DRAFT:
            raise TemplateImmutable()
        return super().delete(*args, **kwargs)

    @property
    def label(self) -> str:
        owner = self.practice.name if self.practice_id and self.practice else "Numo9"
        return f"{owner} v{self.version}"
