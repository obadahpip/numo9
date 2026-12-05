"""Sheet templates and their versions (L-03-T02).

- ``SheetTemplate`` — a working-paper template of **one** owner: Numo9 itself (``scope`` =
  builtin: the lead schedule, bank / AR / AP reconciliations, CCA continuity, loan continuity and
  book reconciliation of L-03-T07, identified by ``key``), a **practice** (``practice`` set:
  available to every organisation the practice actively serves) or an **organisation**
  (``organisation`` set) — exactly one, by a database check. ``category`` groups the gallery.
- ``TemplateVersion`` — version 1, 2, 3… of a template: its ``content`` (the tabs — name, cells in
  the stored form of ``numo9.sheets.cells``, freeze panes, column widths — with ``{{parameter}}``
  placeholders, ``numo9.sheets.instantiate``) and ``notes``. Draft → Published: a **published
  version is immutable** — ``save()`` raises ``TemplateVersionImmutable`` for any change and
  ``delete()`` always raises; a change is a new version. New sheets use the latest published
  version (``SheetTemplate.current``).

These are **platform models** (allow-listed in ``tenancy.checks``, like I-04's depreciation
templates): a built-in or practice template belongs to no organisation, so they can't be
``OrgOwnedModel``s; they hold layouts and formulas, no business records. They are read and written
only through ``numo9.sheets.templates``, which limits them to the organisation of the request and
the practices serving it.
"""

from __future__ import annotations

import uuid
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

#: Content limits: tabs per template, filled cells per tab (as a worksheet).
MAX_TEMPLATE_TABS = 20


class TemplateVersionImmutable(ValidationError):
    """A published template version can't be changed or deleted: publish a new version."""

    def __init__(self) -> None:
        super().__init__(
            _("A published template version can't be changed: publish a new version instead."),
            code="sheets.template.immutable",
        )


class TemplateScope(models.TextChoices):
    BUILTIN = "builtin", _("Built-in")
    PRACTICE = "practice", _("Practice")
    ORGANISATION = "organisation", _("Organisation")


class TemplateCategory(models.TextChoices):
    LEAD_SCHEDULE = "lead_schedule", _("Lead schedule")
    BANK_REC = "bank_rec", _("Bank reconciliation")
    AR_REC = "ar_rec", _("AR reconciliation")
    AP_REC = "ap_rec", _("AP reconciliation")
    CCA_CONTINUITY = "cca_continuity", _("CCA continuity")
    LOAN_CONTINUITY = "loan_continuity", _("Loan continuity")
    BOOK_RECONCILIATION = "book_reconciliation", _("Book reconciliation")
    OTHER = "other", _("Other")


class TemplateVersionStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    PUBLISHED = "published", _("Published")


class SheetTemplate(models.Model):
    """A working-paper template of Numo9, a practice or an organisation (module docstring)."""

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
    key = models.SlugField(_("key"), max_length=60, blank=True)
    name = models.CharField(_("name"), max_length=200)
    description = models.CharField(_("description"), max_length=500, blank=True)
    category = models.CharField(
        _("category"),
        max_length=24,
        choices=TemplateCategory.choices,
        default=TemplateCategory.OTHER,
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
    archived_at = models.DateTimeField(_("archived at"), null=True, blank=True)

    class Meta:
        ordering = ("scope", "name")
        verbose_name = _("sheet template")
        verbose_name_plural = _("sheet templates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        scope=TemplateScope.BUILTIN,
                        organisation__isnull=True,
                        practice__isnull=True,
                    )
                    & ~models.Q(key="")
                )
                | models.Q(
                    scope=TemplateScope.PRACTICE,
                    practice__isnull=False,
                    organisation__isnull=True,
                )
                | models.Q(
                    scope=TemplateScope.ORGANISATION,
                    organisation__isnull=False,
                    practice__isnull=True,
                ),
                name="sheets_template_one_owner",
            ),
            models.UniqueConstraint(
                fields=("key",),
                condition=models.Q(scope=TemplateScope.BUILTIN),
                name="sheets_template_builtin_key_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(category__in=TemplateCategory.values),
                name="sheets_template_category_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def current(self) -> TemplateVersion | None:
        """The latest published version (what new sheets use)."""
        found: TemplateVersion | None = (
            self.versions.filter(status=TemplateVersionStatus.PUBLISHED).order_by("-number").first()
        )
        return found


class TemplateVersion(models.Model):
    """A numbered version of a template; immutable once published (module docstring)."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    template = models.ForeignKey(
        SheetTemplate,
        on_delete=models.PROTECT,
        related_name="versions",
        verbose_name=_("template"),
    )
    number = models.PositiveIntegerField(_("version"))
    status = models.CharField(
        _("status"),
        max_length=12,
        choices=TemplateVersionStatus.choices,
        default=TemplateVersionStatus.DRAFT,
    )
    content = models.JSONField(
        _("content"), default=dict, help_text=_('{"tabs": [{"name", "cells", …}]}')
    )
    notes = models.CharField(_("notes"), max_length=500, blank=True)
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

    class Meta:
        ordering = ("template", "-number")
        verbose_name = _("sheet template version")
        verbose_name_plural = _("sheet template versions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("template", "number"), name="sheets_templateversion_number_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=TemplateVersionStatus.values),
                name="sheets_templateversion_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status=TemplateVersionStatus.DRAFT)
                | models.Q(published_at__isnull=False),
                name="sheets_templateversion_published_dated",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.template.name} v{self.number}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None:
            stored = (
                TemplateVersion.objects.filter(pk=self.pk)
                .values("status", "content", "notes", "number", "template_id", "published_at")
                .first()
            )
            if stored is not None and stored["status"] == TemplateVersionStatus.PUBLISHED:
                raise TemplateVersionImmutable()
        self.clean_content()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        if self.is_published:
            raise TemplateVersionImmutable()
        return super().delete(*args, **kwargs)

    @property
    def is_published(self) -> bool:
        return self.status == TemplateVersionStatus.PUBLISHED

    def clean_content(self) -> None:
        """Refuse content that isn't ``{"tabs": [...]}`` with valid tab names and cells."""
        from .cells import validate_cells
        from .models import TAB_NAME, SheetsError

        tabs = self.content.get("tabs") if isinstance(self.content, dict) else None
        if not isinstance(tabs, list) or not 1 <= len(tabs) <= MAX_TEMPLATE_TABS:
            raise SheetsError.on(
                "content",
                _("A template has 1 to %(max)s tabs."),
                "sheets.template.tabs",
                max=MAX_TEMPLATE_TABS,
            )
        names: set[str] = set()
        for tab in tabs:
            name = str(tab.get("name", "")).strip() if isinstance(tab, dict) else ""
            if not TAB_NAME.match(name) or name.lower() in names:
                raise SheetsError.on(
                    "content", _("Tab names must be valid and unique."), "sheets.template.tab_name"
                )
            names.add(name.lower())
            validate_cells(tab.get("cells", {}))
