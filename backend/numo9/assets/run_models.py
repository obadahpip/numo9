"""Book depreciation runs (I-02-T04): ``DepreciationRun`` and its ``DepreciationLine`` rows.

Imported by ``numo9.assets.models`` (Django finds the models there); kept in their own module so
the register's models and the runs evolve separately.

``DepreciationRun`` — one "run depreciation to <period end>" of an organisation (org-owned,
audited, row-level security):

- ``period_end`` — the last day amortized (a month end); ``period_start`` — the first day of the
  earliest month the run charged (the month after the previous run, earlier for catch-up months
  of assets registered late);
- ``status`` — *Preview* (being built inside the post transaction) → *Posted* (its journal is in
  the ledger) → *Rolled back* (the journal reversed, I-02-T08). **One posted run per organisation
  and period end** (``assets_run_one_posted_per_period``, a partial unique constraint): a second
  post of the same period is refused by the database even if two workers get past every check;
- ``journal`` — the depreciation journal (type ``depreciation``, accounting book, I-02-T06);
  ``reversal_journal`` — the journal that reversed it; both PROTECT: a run's journals are never
  deleted under it;
- ``source`` — a person (manual) or the monthly auto-run (scheduler, I-02-T09);
  ``idempotency_key`` — ``depreciation:<org>:<period end>``, the same for every attempt at the
  period (the auto-run's job key);
- ``total`` / ``asset_count`` — the journal's total and how many assets it charged;
- who and when: ``created_by`` (OrgOwnedModel), ``posted_at`` / ``posted_by``,
  ``rolled_back_at`` / ``rolled_back_by`` / ``rollback_reason`` (required to roll back).

``DepreciationLine`` — one asset's charge in a run, per book (``book`` is always *accounting*
here; the tax book is I-03's): the months it covers (``period_start`` … ``period_end``,
``months``), the accumulated amortization before (``opening_accumulated``), the ``amount`` and the
accumulated amortization and book value after; ``year_opening_accumulated`` — the accumulated
amortization at the start of the fiscal year of ``period_end`` (declining balance continues the
year from it at the next run, I-02-T03); ``method`` — the method the charge used (a later change of
method is prospective). One line per run, asset and book. Lines aren't audited one by one: the
run's ``assets.depreciation_run.posted`` event and the journal's posting event are their record.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

MONEY_DIGITS = 18
MONEY_PLACES = 2
BOOK_ACCOUNTING = "accounting"


class RunStatus(models.TextChoices):
    PREVIEW = "preview", _("Preview")
    POSTED = "posted", _("Posted")
    ROLLED_BACK = "rolled_back", _("Rolled back")


class RunSource(models.TextChoices):
    MANUAL = "manual", _("Person")
    SCHEDULER = "scheduler", _("Monthly auto-run")


def money_field(label: Any) -> Any:
    """A money column (18 digits, 2 places, 0.00 by default)."""
    return models.DecimalField(
        label, max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=Decimal("0.00")
    )


class DepreciationRun(AuditedModel, OrgOwnedModel):
    """A depreciation run of the organisation (module docstring)."""

    period_end = models.DateField(_("period end"))
    period_start = models.DateField(_("first day charged"), null=True, blank=True)
    status = models.CharField(
        _("status"), max_length=12, choices=RunStatus.choices, default=RunStatus.PREVIEW
    )
    source = models.CharField(
        _("source"), max_length=10, choices=RunSource.choices, default=RunSource.MANUAL
    )
    idempotency_key = models.CharField(_("idempotency key"), max_length=120, blank=True)
    journal = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal"),
    )
    reversal_journal = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reversal journal"),
    )
    total = money_field(_("total"))
    asset_count = models.PositiveIntegerField(_("assets"), default=0)
    posted_at = models.DateTimeField(_("posted at"), null=True, blank=True)
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("posted by"),
    )
    rolled_back_at = models.DateTimeField(_("rolled back at"), null=True, blank=True)
    rolled_back_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("rolled back by"),
    )
    rollback_reason = models.CharField(_("rollback reason"), max_length=500, blank=True)

    class Meta:
        ordering = ("-period_end", "-created_at")
        verbose_name = _("depreciation run")
        verbose_name_plural = _("depreciation runs")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "period_end"),
                condition=models.Q(status=RunStatus.POSTED, deleted_at__isnull=True),
                name="assets_run_one_posted_per_period",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=RunStatus.values),
                name="assets_run_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(source__in=RunSource.values),
                name="assets_run_source_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status=RunStatus.PREVIEW) | models.Q(journal__isnull=False),
                name="assets_run_posted_has_journal",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=RunStatus.ROLLED_BACK)
                | (models.Q(reversal_journal__isnull=False) & ~models.Q(rollback_reason="")),
                name="assets_run_rolled_back_has_reversal_and_reason",
            ),
            models.CheckConstraint(
                condition=models.Q(period_start__isnull=True)
                | models.Q(period_start__lte=models.F("period_end")),
                name="assets_run_dates_ordered",
            ),
            models.CheckConstraint(
                condition=models.Q(total__gte=0), name="assets_run_total_not_negative"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "status", "period_end"), name="assets_run_status_idx"
            ),
        ]

    def __str__(self) -> str:
        return self.audit_label()

    def audit_label(self) -> str:
        return str(_("Depreciation run to %(date)s") % {"date": self.period_end.isoformat()})


class DepreciationLine(OrgOwnedModel):
    """One asset's charge in a run, per book (module docstring)."""

    run = models.ForeignKey(
        DepreciationRun, on_delete=models.PROTECT, related_name="lines", verbose_name=_("run")
    )
    asset = models.ForeignKey(
        "assets.FixedAsset",
        on_delete=models.PROTECT,
        related_name="depreciation_lines",
        verbose_name=_("asset"),
    )
    asset_type = models.ForeignKey(
        "assets.AssetType", on_delete=models.PROTECT, related_name="+", verbose_name=_("asset type")
    )
    book = models.CharField(_("book"), max_length=10, default=BOOK_ACCOUNTING)
    method = models.CharField(_("method"), max_length=2)
    period_start = models.DateField(_("first day charged"))
    period_end = models.DateField(_("last day charged"))
    months = models.PositiveIntegerField(_("months"), default=0)
    opening_accumulated = money_field(_("opening accumulated amortization"))
    amount = money_field(_("amount"))
    closing_accumulated = money_field(_("closing accumulated amortization"))
    closing_nbv = money_field(_("closing book value"))
    year_opening_accumulated = models.DecimalField(
        _("accumulated amortization at the start of the fiscal year"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ("run", "asset_id")
        verbose_name = _("depreciation line")
        verbose_name_plural = _("depreciation lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("run", "asset", "book"), name="assets_runline_one_per_asset_and_book"
            ),
            models.CheckConstraint(
                condition=models.Q(book=BOOK_ACCOUNTING), name="assets_runline_book_accounting"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gte=0), name="assets_runline_amount_not_negative"
            ),
            models.CheckConstraint(
                condition=models.Q(period_start__lte=models.F("period_end")),
                name="assets_runline_dates_ordered",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    closing_accumulated=models.F("opening_accumulated") + models.F("amount")
                ),
                name="assets_runline_rolls_forward",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.run_id}:{self.asset_id}"


class AssetSettings(AuditedModel, OrgOwnedModel):
    """The organisation's fixed-asset settings (I-02-T09), one row per organisation, created with
    its defaults the first time they are read (``numo9.assets.jobs.asset_settings``).

    ``auto_run_depreciation`` — post the month's depreciation run by itself after each month end
    (the monthly auto-run: Celery beat, I-02-T09). **Off by default**: an accountant usually
    reviews the preview before posting."""

    auto_run_depreciation = models.BooleanField(
        _("run depreciation automatically each month"), default=False, db_default=False
    )

    class Meta:
        verbose_name = _("fixed-asset settings")
        verbose_name_plural = _("fixed-asset settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(deleted_at__isnull=True),
                name="assets_settings_one_per_org",
            ),
        ]

    def __str__(self) -> str:
        return str(_("Fixed-asset settings"))
