"""Sheets — working papers (L-01-T03).

``Workbook`` — a working paper of the organisation (a lead schedule, a bank reconciliation):

- ``name`` — unique in the organisation with case ignored among live workbooks;
- ``period_start`` / ``period_end`` — the period it documents (optional; end not before start).
  The sheets list filters by it, L-03 resolves template parameters and the period lock from it;
- ``tags`` — free labels ("Year-end", "Bank") for the list's tag filter (≤ 10, 40 characters);
- ``template_origin`` / ``template_ref`` — the template it was made from (empty = a blank sheet).
  L-01 only stores and filters them; L-03 (``SheetTemplate`` / ``TemplateVersion``) fills them;
- ``version`` — the structure version: +1 when a tab is added, renamed, moved or deleted, so a
  client knows its tab list is stale.

``Worksheet`` — a tab of a workbook: ``name`` (Excel's rules: 1–31 characters, none of
``: \\ / ? * [ ]``, not starting or ending with ``'``; unique in the workbook with case ignored
among live tabs — formulas refer to tabs by name), ``position`` (tab order), ``frozen_rows`` /
``frozen_cols`` (freeze panes) and ``col_widths`` (``{"A": 180}``, pixels). Deleting a tab is a soft
delete; formulas naming it show ``#REF!``. A workbook keeps at least one live tab.

``CellData`` — the cells of one worksheet as **one sparse JSON object** (spec §1,
``numo9.sheets.cells``) with ``version`` — +1 on every saved patch (optimistic concurrency, T09).
It is its own table (one-to-one with the tab) so listing workbooks and tabs never reads the cells.
A 200 × 50 sheet of numbers and formulas is stored in < 200 KB (``tests/test_sheets_models.py``).
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.contacts.fields import PortableArrayField
from numo9.tenancy.models import OrgOwnedModel

from .cells import MAX_COLS, MAX_ROWS, validate_cells

MAX_TAGS = 10
TAG_MAX = 40
MAX_TABS = 50
#: A tab name: Excel's rules (31 characters, no : \ / ? * [ ], no leading / trailing quote).
TAB_NAME = re.compile(r"^(?!')[^:\\/?*\[\]]{1,31}(?<!')$")
#: A merged range (L-04): two cell addresses.
MERGE = re.compile(r"^[A-Z]{1,3}[1-9][0-9]{0,4}:[A-Z]{1,3}[1-9][0-9]{0,4}$")


class SheetsError(ValidationError):
    """A refused change to a sheet: ``{field: [error]}``, each with a stable ``sheets.…`` code."""

    @classmethod
    def on(cls, field: str, message: Any, code: str, **params: Any) -> SheetsError:
        return cls({field: ValidationError(message, code=code, params=params or None)})


def clean_tags(tags: Any) -> list[str]:
    """Trimmed, de-duplicated (case ignored) tags in their first spelling."""
    if not isinstance(tags, list | tuple):
        raise SheetsError.on("tags", _("Tags are a list of words."), "sheets.workbook.tags")
    cleaned: list[str] = []
    for tag in tags:
        text = str(tag).strip()
        if not text or text.lower() in (t.lower() for t in cleaned):
            continue
        if len(text) > TAG_MAX:
            raise SheetsError.on(
                "tags",
                _("A tag has at most %(max)s characters."),
                "sheets.workbook.tag_too_long",
                max=TAG_MAX,
            )
        cleaned.append(text)
    if len(cleaned) > MAX_TAGS:
        raise SheetsError.on(
            "tags", _("At most %(max)s tags."), "sheets.workbook.too_many_tags", max=MAX_TAGS
        )
    return cleaned


class Workbook(AuditedModel, OrgOwnedModel):
    """A working paper (module docstring)."""

    name = models.CharField(_("name"), max_length=200)
    period_start = models.DateField(_("period start"), null=True, blank=True)
    period_end = models.DateField(_("period end"), null=True, blank=True)
    tags = PortableArrayField(
        models.CharField(max_length=TAG_MAX), verbose_name=_("tags"), default=list, blank=True
    )
    template_origin = models.CharField(_("template"), max_length=200, blank=True)
    template_ref = models.UUIDField(_("template version"), null=True, blank=True)
    version = models.PositiveIntegerField(_("version"), default=1)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("updated by"),
    )
    # Sign-off (L-03-T05): prepared, then reviewed by someone else; cleared by any later change.
    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("prepared by"),
    )
    prepared_at = models.DateTimeField(_("prepared at"), null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reviewed by"),
    )
    reviewed_at = models.DateTimeField(_("reviewed at"), null=True, blank=True)

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"version", "updated_by"})

    class Meta:
        ordering = ("name",)
        verbose_name = _("workbook")
        verbose_name_plural = _("workbooks")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="sheets_workbook_name_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(period_start__isnull=True)
                | models.Q(period_end__isnull=True)
                | models.Q(period_end__gte=models.F("period_start")),
                name="sheets_workbook_period_order",
            ),
            models.CheckConstraint(
                condition=models.Q(reviewed_at__isnull=True) | models.Q(prepared_at__isnull=False),
                name="sheets_workbook_reviewed_after_prepared",
            ),
            models.CheckConstraint(
                condition=models.Q(reviewed_by__isnull=True)
                | models.Q(prepared_by__isnull=True)
                | ~models.Q(reviewed_by=models.F("prepared_by")),
                name="sheets_workbook_reviewer_not_preparer",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["organisation", "period_end"], name="sheets_wb_period_idx"),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def read_only(self) -> bool:
        """Whether cells may change. L-03-T06 makes a sheet of a locked GL period read-only; in
        L-01 only a deleted workbook is."""
        return self.deleted_at is not None

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.name = (self.name or "").strip()
        if not self.name:
            raise SheetsError.on("name", _("Give the sheet a name."), "sheets.workbook.name")
        self.tags = clean_tags(self.tags or [])
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise SheetsError.on(
                "period_end",
                _("The period can't end before it starts."),
                "sheets.workbook.period_order",
            )
        taken = (
            Workbook._base_manager.filter(
                organisation_id=self.organisation_id,
                deleted_at__isnull=True,
                name__iexact=self.name,
            )
            .exclude(pk=self.pk)
            .exists()
        )
        if taken:
            raise SheetsError.on(
                "name",
                _("The name %(name)s is already used by another sheet."),
                "sheets.workbook.name_taken",
                name=self.name,
            )
        super().save(*args, **kwargs)

    @classmethod
    def create(
        cls,
        organisation: Any,
        *,
        name: str,
        created_by: Any = None,
        period_start: dt.date | None = None,
        period_end: dt.date | None = None,
        tags: list[str] | None = None,
        first_tab: str = "Sheet1",
        **extra: Any,
    ) -> Workbook:
        """A workbook with its first (empty) tab."""
        with transaction.atomic():
            workbook = cls(
                organisation=organisation,
                name=name,
                created_by=created_by,
                updated_by=created_by,
                period_start=period_start,
                period_end=period_end,
                tags=tags or [],
                **extra,
            )
            workbook.save()
            Worksheet.add(workbook, first_tab, created_by=created_by)
        return workbook

    def live_sheets(self) -> models.QuerySet[Worksheet]:
        return self.sheets.filter(deleted_at__isnull=True).order_by("position", "id")


class Worksheet(OrgOwnedModel):
    """A tab of a workbook (module docstring)."""

    workbook = models.ForeignKey(
        Workbook, on_delete=models.PROTECT, related_name="sheets", verbose_name=_("workbook")
    )
    name = models.CharField(_("name"), max_length=31)
    position = models.PositiveSmallIntegerField(_("position"), default=0)
    frozen_rows = models.PositiveSmallIntegerField(_("frozen rows"), default=0)
    frozen_cols = models.PositiveSmallIntegerField(_("frozen columns"), default=0)
    col_widths = models.JSONField(_("column widths"), default=dict, blank=True)
    #: Merged ranges (``["A1:C1"]``) kept from an XLSX import and written back on export (L-04).
    merges = models.JSONField(_("merged cells"), default=list, blank=True)

    class Meta:
        ordering = ("workbook", "position", "id")
        verbose_name = _("worksheet")
        verbose_name_plural = _("worksheets")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "workbook",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="sheets_worksheet_name_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(frozen_rows__lte=MAX_ROWS, frozen_cols__lte=MAX_COLS),
                name="sheets_worksheet_frozen_range",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def workbook_public_id(self) -> Any:
        """The workbook's public id (URLs ``sheets/<workbook>/tabs/<tab>``)."""
        return self.workbook.public_id

    def clean_name(self) -> None:
        self.name = (self.name or "").strip()
        if not TAB_NAME.match(self.name):
            raise SheetsError.on(
                "name",
                _(
                    "A tab name has 1 to 31 characters, none of : \\ / ? * [ ] and doesn't "
                    "start or end with an apostrophe."
                ),
                "sheets.sheet.name",
            )
        taken = (
            Worksheet._base_manager.filter(
                workbook_id=self.workbook_id, deleted_at__isnull=True, name__iexact=self.name
            )
            .exclude(pk=self.pk)
            .exists()
        )
        if taken:
            raise SheetsError.on(
                "name",
                _("This workbook already has a tab named %(name)s."),
                "sheets.sheet.name_taken",
                name=self.name,
            )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean_name()
        if self.frozen_rows > MAX_ROWS or self.frozen_cols > MAX_COLS:
            raise SheetsError.on(
                "frozen_rows", _("Freeze panes must stay inside the sheet."), "sheets.sheet.frozen"
            )
        if not isinstance(self.merges, list) or not all(
            isinstance(m, str) and MERGE.match(m) for m in self.merges
        ):
            raise SheetsError.on(
                "merges", _("Merged cells are ranges like A1:C1."), "sheets.sheet.merges"
            )
        if not isinstance(self.col_widths, dict) or not all(
            isinstance(w, int) and 24 <= w <= 1000 for w in self.col_widths.values()
        ):
            raise SheetsError.on(
                "col_widths",
                _("Column widths are 24 to 1,000 pixels."),
                "sheets.sheet.col_widths",
            )
        super().save(*args, **kwargs)

    @classmethod
    def add(cls, workbook: Workbook, name: str, *, created_by: Any = None) -> Worksheet:
        """A new last tab with its empty cells."""
        live = workbook.sheets.filter(deleted_at__isnull=True)
        if live.count() >= MAX_TABS:
            raise SheetsError.on(
                "name",
                _("A workbook has at most %(max)s tabs."),
                "sheets.sheet.too_many",
                max=MAX_TABS,
            )
        last = live.aggregate(m=models.Max("position"))["m"]
        with transaction.atomic():
            sheet = cls(
                organisation_id=workbook.organisation_id,
                workbook=workbook,
                name=name,
                position=0 if last is None else last + 1,
                created_by=created_by,
            )
            sheet.save()
            CellData(
                organisation_id=workbook.organisation_id, worksheet=sheet, created_by=created_by
            ).save()
        return sheet


class CellData(OrgOwnedModel):
    """The cells of one worksheet, sparse JSON, with the patch version (module docstring)."""

    worksheet = models.OneToOneField(
        Worksheet, on_delete=models.PROTECT, related_name="data", verbose_name=_("worksheet")
    )
    cells = models.JSONField(_("cells"), default=dict, blank=True)
    version = models.PositiveIntegerField(_("version"), default=0)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("updated by"),
    )

    class Meta:
        verbose_name = _("cell data")
        verbose_name_plural = _("cell data")

    def __str__(self) -> str:
        return f"{self.worksheet_id} v{self.version}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        validate_cells(self.cells)
        super().save(*args, **kwargs)


class CellChange(OrgOwnedModel):
    """One saved patch of a worksheet's cells (L-01-T09): the version it produced, the cells it
    changed and who saved it. The optimistic merge reads it — a patch based on version n conflicts
    only on cells changed by patches after n — and it is the cells' change trail (L-03 snapshots
    build on it)."""

    worksheet = models.ForeignKey(
        Worksheet, on_delete=models.PROTECT, related_name="changes", verbose_name=_("worksheet")
    )
    version = models.PositiveIntegerField(_("version"))
    cells = PortableArrayField(
        models.CharField(max_length=10), verbose_name=_("cells"), default=list, blank=True
    )

    class Meta:
        ordering = ("worksheet", "version")
        verbose_name = _("cell change")
        verbose_name_plural = _("cell changes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("worksheet", "version"), name="sheets_cellchange_version_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.worksheet_id} v{self.version}"


class VersionReason(models.TextChoices):
    SAVE_POINT = "save_point", _("Save point")
    PREPARED = "prepared", _("Prepared")
    REVIEWED = "reviewed", _("Reviewed")
    CREATED = "created", _("Created from template")


class SheetVersion(OrgOwnedModel):
    """A snapshot of a workbook (L-03-T04): every live tab — name, position, freeze panes, column
    widths and cells as stored (formulas with the values shown then) — taken on a manual **save
    point** (with its reason) and on every **sign-off** (L-03-T05). Versions are numbered per
    workbook and never change (``save()`` refuses an update); restoring one creates a **copy**
    (``numo9.sheets.versions.restore_copy``), the workbook itself is never overwritten."""

    workbook = models.ForeignKey(
        Workbook, on_delete=models.PROTECT, related_name="versions", verbose_name=_("workbook")
    )
    number = models.PositiveIntegerField(_("version"))
    reason = models.CharField(_("reason"), max_length=12, choices=VersionReason.choices)
    note = models.CharField(_("note"), max_length=200, blank=True)
    snapshot = models.JSONField(_("snapshot"), default=dict)

    class Meta:
        ordering = ("workbook", "-number")
        verbose_name = _("sheet version")
        verbose_name_plural = _("sheet versions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("workbook", "number"), name="sheets_sheetversion_number_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(reason__in=VersionReason.values),
                name="sheets_sheetversion_reason_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.workbook_id} v{self.number}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None and SheetVersion._base_manager.filter(pk=self.pk).exists():
            raise SheetsError.on(
                "version", _("A saved version can't be changed."), "sheets.version.immutable"
            )
        super().save(*args, **kwargs)


from .template_models import (  # noqa: E402 — the L-03 template models live in their own module
    SheetTemplate,
    TemplateCategory,
    TemplateScope,
    TemplateVersion,
    TemplateVersionImmutable,
    TemplateVersionStatus,
)

__all__ = [
    "CellChange",
    "CellData",
    "SheetTemplate",
    "SheetVersion",
    "SheetsError",
    "TemplateCategory",
    "TemplateScope",
    "TemplateVersion",
    "TemplateVersionImmutable",
    "TemplateVersionStatus",
    "VersionReason",
    "Workbook",
    "Worksheet",
]
