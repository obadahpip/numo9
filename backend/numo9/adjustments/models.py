"""Proposed adjustments (K-10-T02): adjusting journal entries drafted beside the trial balance.

``ProposedAdjustment`` — one AJE of the organisation:

- ``number`` — AJE-1, AJE-2 … per organisation (``label``), given when it is created and never
  reused (a discarded AJE keeps its number);
- ``date`` — the date its journal will carry (usually the period end);
- ``description`` — what it adjusts; it becomes the journal's narration;
- ``book`` — the book(s) it adjusts: both (default), accounting only or tax only (ADR-0008);
  every line of its journal carries this book;
- ``journal_type`` — Adjusting, Reclass or Tax adjustment (the C-03 journal types an AJE may be);
- ``status`` — Draft → Posted, or Draft → Discarded. A draft never touches the ledger; posted and
  discarded adjustments can't change;
- ``journal`` — the manual journal it became (K-10-T05): set when it is sent for approval or
  posted; while that journal awaits approval the adjustment is still a draft (it stays in the
  adjusted trial balance's adjustment columns until the journal posts).

``ProposedAdjustmentLine`` — its lines: account, debit or credit (≥ 0, money 18,2), a line note
and, on a tax adjustment's P&L line, the Schedule 1 category (K-07-T04).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.ledger.models import MONEY_DIGITS, MONEY_PLACES, Book, JournalCategory
from numo9.tenancy.models import Organisation, OrgOwnedModel

ZERO = Decimal("0.00")


class AdjustmentStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    POSTED = "posted", _("Posted")
    DISCARDED = "discarded", _("Discarded")


class AdjustmentType(models.TextChoices):
    """The journal types an adjustment may be (a subset of ``JournalCategory``)."""

    ADJUSTING = JournalCategory.ADJUSTING.value, _("Adjusting")
    RECLASS = JournalCategory.RECLASS.value, _("Reclass")
    TAX_ADJUSTMENT = JournalCategory.TAX_ADJUSTMENT.value, _("Tax adjustment")


class ProposedAdjustment(AuditedModel, OrgOwnedModel):
    number = models.PositiveIntegerField(_("number"))
    date = models.DateField(_("date"))
    description = models.CharField(_("description"), max_length=500, blank=True)
    book = models.CharField(_("book"), max_length=16, choices=Book.choices, default=Book.BOTH)
    journal_type = models.CharField(
        _("journal type"),
        max_length=20,
        choices=AdjustmentType.choices,
        default=AdjustmentType.ADJUSTING,
    )
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=AdjustmentStatus.choices,
        default=AdjustmentStatus.DRAFT,
    )
    journal = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal"),
    )
    posted_at = models.DateTimeField(_("posted at"), null=True, blank=True)
    discarded_at = models.DateTimeField(_("discarded at"), null=True, blank=True)

    class Meta:
        ordering = ("number",)
        verbose_name = _("proposed adjustment")
        verbose_name_plural = _("proposed adjustments")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "number"), name="adjustments_number_unique_per_org"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=AdjustmentStatus.values),
                name="adjustments_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(book__in=Book.values), name="adjustments_book_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(journal_type__in=AdjustmentType.values),
                name="adjustments_journal_type_valid",
            ),
            # Posted ⇒ the journal it became is known.
            models.CheckConstraint(
                condition=~models.Q(status="posted") | models.Q(journal__isnull=False),
                name="adjustments_posted_has_journal",
            ),
        ]

    def __str__(self) -> str:
        return self.label

    @property
    def label(self) -> str:
        return f"AJE-{self.number}"

    @property
    def is_draft(self) -> bool:
        return self.status == AdjustmentStatus.DRAFT

    @classmethod
    def next_number(cls, organisation: Organisation) -> int:
        """The organisation's next AJE number (call inside a transaction for a gap-free, unique
        number: the organisation row is locked until it commits). Discarded numbers aren't
        reused: the highest number ever given + 1."""
        Organisation.objects.select_for_update().filter(pk=organisation.pk).first()
        top = cls._base_manager.filter(organisation=organisation).aggregate(
            top=models.Max("number")
        )["top"]
        return int(top or 0) + 1

    def totals(self) -> tuple[Decimal, Decimal]:
        lines: Any = self.lines.all()
        return (
            sum((line.debit for line in lines), ZERO),
            sum((line.credit for line in lines), ZERO),
        )


class ProposedAdjustmentLine(OrgOwnedModel):
    adjustment = models.ForeignKey(
        ProposedAdjustment,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name=_("adjustment"),
    )
    line_no = models.PositiveSmallIntegerField(_("line"))
    account = models.ForeignKey(
        "ledger.Account", on_delete=models.PROTECT, related_name="+", verbose_name=_("account")
    )
    debit = models.DecimalField(
        _("debit"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=ZERO
    )
    credit = models.DecimalField(
        _("credit"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=ZERO
    )
    description = models.CharField(_("line note"), max_length=500, blank=True)
    tax_category = models.ForeignKey(
        "ledger.TaxAdjustmentCategory",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("tax adjustment category"),
    )

    class Meta:
        ordering = ("adjustment", "line_no")
        verbose_name = _("proposed adjustment line")
        verbose_name_plural = _("proposed adjustment lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("adjustment", "line_no"), name="adjustments_line_no_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(debit__gte=0, credit__gte=0),
                name="adjustments_line_amounts_not_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.adjustment_id}#{self.line_no}"
