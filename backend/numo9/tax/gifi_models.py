"""GIFI mappings with an effective date (G-07-T02) and the Schedule 141 data block (G-07-T06).

``GifiMapping`` — "from ``effective_from`` on, the account reports on GIFI ``gifi``": a dated
change of an account's GIFI code (a mid-year remapping). The account's own ``Account.gifi``
(C-01, set by the template, the chart drawer or the G-07 mapper without a date) is the **base**
mapping, in force whenever no dated mapping applies. Resolution on a date
(``numo9.tax.gifi_mapping.resolve``) is, for each account:

1. the latest dated mapping with ``effective_from`` ≤ the date;
2. else the account's base ``gifi``;
3. else the parent's resolution (sub-accounts inherit the parent's mapping unless they have their
   own, C-01 tree), up the tree.

Mappings refer to the account by id, so a renumbered account (C-01-T07) keeps them. One mapping
per account and date (database constraint); every change is in the audit log.
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel


class GifiMapping(AuditedModel, OrgOwnedModel):
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="gifi_mappings",
        verbose_name=_("account"),
    )
    gifi = models.ForeignKey(
        "ledger.GifiCode",
        to_field="code",
        db_column="gifi_code",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("GIFI code"),
    )
    effective_from = models.DateField(_("effective from"))
    note = models.CharField(_("note"), max_length=200, blank=True)

    class Meta:
        ordering = ("account", "effective_from")
        verbose_name = _("GIFI mapping")
        verbose_name_plural = _("GIFI mappings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("account", "effective_from"),
                condition=models.Q(deleted_at__isnull=True),
                name="tax_gifimapping_one_per_account_date",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "account", "effective_from"),
                name="tax_gifimapping_lookup_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.account_id} → {self.gifi_id} from {self.effective_from}"

    def clean(self) -> None:
        from .gifi_mapping import GifiError, validate_mapping

        if self.account.organisation_id != self.organisation_id:
            raise GifiError(
                _("The account belongs to another organisation."), code="tax.gifi.account_org"
            )
        validate_mapping(self.account, self.gifi_id)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        super().save(*args, **kwargs)


# ---- Schedule 141 — notes checklist (G-07-T06) ---------------------------------------------------


class EngagementType(models.TextChoices):
    """The accountant's involvement with the financial statements (Schedule 141 Part 2)."""

    AUDIT = "audit", _("Audit report")
    REVIEW = "review", _("Review engagement report")
    COMPILATION = "compilation", _("Compilation engagement (formerly Notice to Reader)")
    NONE = "none", _("No accountant's report (prepared by the corporation)")


class AccountingStandard(models.TextChoices):
    ASPE = "aspe", _("ASPE")
    IFRS = "ifrs", _("IFRS")
    OTHER = "other", _("Other / disclosed basis")


class Schedule141(AuditedModel, OrgOwnedModel):
    """The Schedule 141 notes-checklist answers of one tax year (G-07-T06), one per year end.

    Until someone saves the year, ``numo9.tax.schedule141.block`` offers defaults: prepared by
    the organisation's practice (its active practice assignment, A-01) with a compilation
    engagement, a professional designation and not connected; no reservation; notes prepared;
    the yes/no flags no. The engagement type moves to K-06's engagement templates when they
    exist; the field stays the record of what was filed.
    """

    year_end = models.DateField(_("tax year end"))
    engagement_type = models.CharField(
        _("type of involvement"),
        max_length=16,
        choices=EngagementType.choices,
        default=EngagementType.COMPILATION,
    )
    prepared_by_practice = models.BooleanField(_("prepared by the practice"), default=True)
    accountant_name = models.CharField(_("accountant or firm"), max_length=200, blank=True)
    professional_designation = models.BooleanField(
        _("the accountant has a professional designation"), default=True
    )
    connected = models.BooleanField(
        _("the accountant is connected with the corporation"), default=False
    )
    reservation = models.BooleanField(_("the report expresses a reservation"), default=False)
    notes_prepared = models.BooleanField(
        _("notes to the financial statements prepared"), default=True
    )
    subsequent_events = models.BooleanField(_("subsequent events disclosed"), default=False)
    asset_revaluation = models.BooleanField(_("assets revalued"), default=False)
    contingent_liabilities = models.BooleanField(
        _("contingent liabilities disclosed"), default=False
    )
    commitments = models.BooleanField(_("commitments disclosed"), default=False)
    joint_ventures = models.BooleanField(
        _("investments in joint ventures or partnerships"), default=False
    )
    accounting_standard = models.CharField(
        _("accounting standards"),
        max_length=8,
        choices=AccountingStandard.choices,
        default=AccountingStandard.ASPE,
    )

    class Meta:
        ordering = ("-year_end",)
        verbose_name = _("Schedule 141")
        verbose_name_plural = _("Schedule 141 answers")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "year_end"),
                condition=models.Q(deleted_at__isnull=True),
                name="tax_schedule141_one_per_year",
            ),
            models.CheckConstraint(
                condition=models.Q(engagement_type__in=EngagementType.values),
                name="tax_schedule141_engagement_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(accounting_standard__in=AccountingStandard.values),
                name="tax_schedule141_standard_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"Schedule 141 {self.year_end}"
