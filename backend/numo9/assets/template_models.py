"""Client depreciation templates (I-04-T02): the method set a practice or an organisation wants
new assets to start with, imported from the client's own file
(``docs/specs/depreciation-templates.md``).

- ``DepreciationTemplate`` — the template of **one** owner: an organisation (``scope`` =
  organisation, ``organisation`` set) or a practice (``scope`` = practice, ``practice`` set) —
  exactly one of the two, by a database check; one live template per owner.
- ``TemplateVersion`` — a version of it **for a tax year** (``tax_year``), numbered 1, 2, 3… per
  template, with the file it came from (``source_filename``, ``mapping``), its **worked example**
  (``example``: the example asset and the expected figures per fiscal year) and the self-test's
  last result (``self_test``). Status: Draft → Published → Superseded. Publishing (I-04-T06)
  freezes it: a published version is **immutable** — ``save()`` raises ``TemplateImmutable``
  except for the one transition the service makes (Published → Superseded, when a newer version
  of the same template and tax year is published), ``delete()`` always raises. One published
  version per template and tax year (partial unique constraint).
- ``TemplateRow`` — one asset category of a version: book method with its rate (declining
  balance) or useful life (straight-line), convention, residual % of cost, CCA class number and
  the half-year flag (empty = the class's default). A row of a published version can't be saved
  or deleted.

These are **platform models** (allow-listed in ``tenancy.checks``): a practice's template belongs
to no organisation, so the rows can't be ``OrgOwnedModel``s. They hold a method set — categories,
rates, class numbers — and no business records of anyone; they are read and written only through
``numo9.assets.templates``, which limits them to the organisation of the request and the
practices serving it (tenant isolation tests in ``tests/test_assets_template_api.py``).
"""

from __future__ import annotations

import uuid
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from .models import (
    CCA_CLASS_NO_PATTERN,
    MAX_USEFUL_LIFE_MONTHS,
    Convention,
    DepreciationMethod,
)

#: The first and last tax year a template may be published for.
MIN_TAX_YEAR = 2000
MAX_TAX_YEAR = 2100


class TemplateImmutable(ValidationError):
    """A published template version (or one of its rows) can't be changed: import a new
    version instead."""

    def __init__(self) -> None:
        super().__init__(
            _("A published template can't be changed: import a new version for the tax year."),
            code="assets.templates.immutable",
        )


class TemplateScope(models.TextChoices):
    ORGANISATION = "organisation", _("Organisation")
    PRACTICE = "practice", _("Practice")


class TemplateStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    PUBLISHED = "published", _("Published")
    SUPERSEDED = "superseded", _("Superseded")


class DepreciationTemplate(models.Model):
    """The depreciation template of one organisation or one practice (module docstring)."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    scope = models.CharField(_("level"), max_length=12, choices=TemplateScope.choices)
    organisation = models.ForeignKey(
        "tenancy.Organisation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("organisation"),
    )
    practice = models.ForeignKey(
        "tenancy.Practice",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("practice"),
    )
    name = models.CharField(_("name"), max_length=120, default="Depreciation template")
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

    class Meta:
        verbose_name = _("depreciation template")
        verbose_name_plural = _("depreciation templates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        scope=TemplateScope.ORGANISATION,
                        organisation__isnull=False,
                        practice__isnull=True,
                    )
                    | models.Q(
                        scope=TemplateScope.PRACTICE,
                        practice__isnull=False,
                        organisation__isnull=True,
                    )
                ),
                name="assets_template_one_owner",
            ),
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(organisation__isnull=False),
                name="assets_template_one_per_organisation",
            ),
            models.UniqueConstraint(
                fields=("practice",),
                condition=models.Q(practice__isnull=False),
                name="assets_template_one_per_practice",
            ),
        ]

    def __str__(self) -> str:
        owner = self.organisation if self.organisation_id else self.practice
        return f"{self.name} · {owner}"


class TemplateVersion(models.Model):
    """A version of a template for a tax year; immutable once published (module docstring)."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    template = models.ForeignKey(
        DepreciationTemplate,
        on_delete=models.PROTECT,
        related_name="versions",
        verbose_name=_("template"),
    )
    number = models.PositiveIntegerField(_("version"))
    tax_year = models.PositiveSmallIntegerField(_("tax year"))
    status = models.CharField(
        _("status"), max_length=12, choices=TemplateStatus.choices, default=TemplateStatus.DRAFT
    )
    source_filename = models.CharField(_("file"), max_length=255, blank=True)
    mapping = models.JSONField(_("column mapping"), default=dict, blank=True)
    example = models.JSONField(
        _("worked example"),
        null=True,
        blank=True,
        help_text=_(
            '{"category", "cost", "in_service_date", "fiscal_year_end", '
            '"years": [{"year", "charge", "closing_nbv"}]}'
        ),
    )
    self_test = models.JSONField(_("self-test result"), null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    published_at = models.DateTimeField(_("published at"), null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("published by"),
    )
    superseded_at = models.DateTimeField(_("superseded at"), null=True, blank=True)

    class Meta:
        ordering = ("template", "-tax_year", "-number")
        verbose_name = _("depreciation template version")
        verbose_name_plural = _("depreciation template versions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("template", "number"), name="assets_templateversion_number_unique"
            ),
            models.UniqueConstraint(
                fields=("template", "tax_year"),
                condition=models.Q(status=TemplateStatus.PUBLISHED),
                name="assets_templateversion_one_published_per_year",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=TemplateStatus.values),
                name="assets_templateversion_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_year__gte=MIN_TAX_YEAR, tax_year__lte=MAX_TAX_YEAR),
                name="assets_templateversion_tax_year_range",
            ),
            models.CheckConstraint(
                condition=models.Q(status=TemplateStatus.DRAFT)
                | models.Q(published_at__isnull=False, example__isnull=False),
                name="assets_templateversion_published_complete",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=TemplateStatus.SUPERSEDED)
                | models.Q(superseded_at__isnull=False),
                name="assets_templateversion_superseded_dated",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.template.name} v{self.number} ({self.tax_year})"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None:
            stored = (
                TemplateVersion.objects.filter(pk=self.pk)
                .values("status", "superseded_at", *self._frozen_fields())
                .first()
            )
            if stored is not None and stored["status"] != TemplateStatus.DRAFT:
                self._refuse_change(stored)
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        if not self.is_draft:
            raise TemplateImmutable()
        return super().delete(*args, **kwargs)

    @property
    def is_draft(self) -> bool:
        return self.status == TemplateStatus.DRAFT

    @property
    def label(self) -> str:
        return f"v{self.number} · {self.tax_year}"

    @staticmethod
    def _frozen_fields() -> tuple[str, ...]:
        return (
            "template_id",
            "number",
            "tax_year",
            "source_filename",
            "mapping",
            "example",
            "self_test",
            "published_at",
            "published_by_id",
        )

    def _refuse_change(self, stored: dict[str, Any]) -> None:
        """A published version only becomes superseded (with its date); nothing else moves."""
        if any(getattr(self, name) != stored[name] for name in self._frozen_fields()):
            raise TemplateImmutable()
        if self.status == stored["status"]:
            if self.superseded_at != stored["superseded_at"]:
                raise TemplateImmutable()
            return
        superseding = (
            stored["status"] == TemplateStatus.PUBLISHED
            and self.status == TemplateStatus.SUPERSEDED
            and self.superseded_at is not None
        )
        if not superseding:
            raise TemplateImmutable()


class TemplateRow(models.Model):
    """One asset category of a template version (module docstring)."""

    version = models.ForeignKey(
        TemplateVersion, on_delete=models.CASCADE, related_name="rows", verbose_name=_("version")
    )
    row_number = models.PositiveIntegerField(_("row in the file"), default=0)
    category = models.CharField(_("category"), max_length=120)
    label = models.CharField(_("description"), max_length=200, blank=True)
    book_method = models.CharField(
        _("book method"), max_length=2, choices=DepreciationMethod.choices
    )
    rate = models.DecimalField(_("rate (%)"), max_digits=5, decimal_places=2, null=True, blank=True)
    life_months = models.PositiveIntegerField(_("useful life (months)"), null=True, blank=True)
    convention = models.CharField(
        _("convention"), max_length=10, choices=Convention.choices, default=Convention.FULL_MONTH
    )
    residual_pct = models.DecimalField(_("residual (%)"), max_digits=5, decimal_places=2, default=0)
    cca_class_no = models.CharField(_("CCA class"), max_length=5)
    half_year_rule = models.BooleanField(_("half-year rule"), null=True, blank=True)

    class Meta:
        ordering = ("version", "row_number", "category")
        verbose_name = _("depreciation template row")
        verbose_name_plural = _("depreciation template rows")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "version",
                Lower("category"),
                name="assets_templaterow_category_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(book_method__in=DepreciationMethod.values),
                name="assets_templaterow_method_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(convention__in=Convention.values),
                name="assets_templaterow_convention_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        book_method=DepreciationMethod.DECLINING_BALANCE,
                        rate__isnull=False,
                        rate__gt=0,
                        rate__lte=100,
                        life_months__isnull=True,
                    )
                    | models.Q(
                        book_method=DepreciationMethod.STRAIGHT_LINE,
                        rate__isnull=True,
                        life_months__isnull=False,
                        life_months__gt=0,
                        life_months__lte=MAX_USEFUL_LIFE_MONTHS,
                    )
                ),
                name="assets_templaterow_method_fields",
            ),
            models.CheckConstraint(
                condition=models.Q(residual_pct__gte=0, residual_pct__lt=100),
                name="assets_templaterow_residual_range",
            ),
            models.CheckConstraint(
                condition=models.Q(cca_class_no__regex=CCA_CLASS_NO_PATTERN),
                name="assets_templaterow_cca_class_format",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.category} · {self.method_label}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self._frozen():
            raise TemplateImmutable()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        if self._frozen():
            raise TemplateImmutable()
        return super().delete(*args, **kwargs)

    @property
    def method_label(self) -> str:
        """``declining balance 20 %``, ``straight-line 60 months``."""
        method = str(DepreciationMethod(self.book_method).label).lower()
        if self.book_method == DepreciationMethod.DECLINING_BALANCE and self.rate is not None:
            return f"{method} {self.rate.normalize():f} %"
        return str(
            _("%(method)s %(months)s months") % {"method": method, "months": self.life_months}
        )

    def _frozen(self) -> bool:
        status = (
            TemplateVersion.objects.filter(pk=self.version_id)
            .values_list("status", flat=True)
            .first()
        )
        return status is not None and status != TemplateStatus.DRAFT
