"""Corporate tax models (G-08).

``CorporateTaxRate`` (G-08-T02) — platform data, the same for every organisation: one rate of one
jurisdiction (``CA`` federal or a province / territory code) and type (small business, general,
abatement) in force from ``effective_from`` to ``effective_to`` (open-ended when empty), with the
business limit on small-business rows. Rates are **data, never code**: the seed
(``data/corporate_tax_rates_ca.json``, sources and notes in the file) is loaded by
``numo9.corptax.rates.seed_corporate_tax_rates``; a change is a new row (the open one ends the day
before). ``client_confirmed`` stays false until the client confirms the seeded value ("client to
confirm"); ``source`` / ``note`` say where the figure comes from and what is uncertain. One row per
(jurisdiction, type, first day); a row's period never overlaps another of the same jurisdiction
and type (``rates.check_overlap``).
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

MONEY_DIGITS = 18
MONEY_PLACES = 2


class CorptaxError(ValidationError):
    """A refused change or computation: ``{field: [error]}`` with a stable ``tax.corporate.…``
    code."""

    @classmethod
    def on(cls, field: str, message: Any, code: str, **params: Any) -> CorptaxError:
        return cls({field: ValidationError(message, code=code, params=params or None)})


class Jurisdiction(models.TextChoices):
    FEDERAL = "CA", _("Federal")
    AB = "AB", _("Alberta")
    BC = "BC", _("British Columbia")
    MB = "MB", _("Manitoba")
    NB = "NB", _("New Brunswick")
    NL = "NL", _("Newfoundland and Labrador")
    NS = "NS", _("Nova Scotia")
    NT = "NT", _("Northwest Territories")
    NU = "NU", _("Nunavut")
    ON = "ON", _("Ontario")
    PE = "PE", _("Prince Edward Island")
    QC = "QC", _("Quebec")
    SK = "SK", _("Saskatchewan")
    YT = "YT", _("Yukon")


#: The provinces and territories (a permanent establishment is in one of them).
PROVINCES: tuple[str, ...] = tuple(code for code in Jurisdiction.values if code != "CA")


class RateType(models.TextChoices):
    SMALL_BUSINESS = "small_business", _("Small business rate")
    GENERAL = "general", _("General rate")
    ABATEMENT = "abatement", _("Federal abatement")


class CorporateTaxRateQuerySet(models.QuerySet["CorporateTaxRate"]):
    def overlapping(self, start: Any, end: Any) -> CorporateTaxRateQuerySet:
        """Rows in force on at least one day of ``start`` … ``end``."""
        return self.filter(effective_from__lte=end).filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=start)
        )


class CorporateTaxRate(models.Model):
    """One effective-dated corporate tax rate (module docstring)."""

    jurisdiction = models.CharField(_("jurisdiction"), max_length=2, choices=Jurisdiction.choices)
    rate_type = models.CharField(_("rate type"), max_length=16, choices=RateType.choices)
    rate = models.DecimalField(
        _("rate (%)"),
        max_digits=7,
        decimal_places=4,
        help_text=_("Percent of taxable income, e.g. 9.0000."),
    )
    business_limit = models.DecimalField(
        _("business limit"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
        help_text=_("Small business rows: income eligible for the small business rate."),
    )
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)
    source = models.CharField(_("source"), max_length=500, blank=True)
    note = models.CharField(_("note"), max_length=1000, blank=True)
    client_confirmed = models.BooleanField(_("confirmed by the client"), default=False)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    objects: ClassVar[Any] = CorporateTaxRateQuerySet.as_manager()

    class Meta:
        ordering = ("jurisdiction", "rate_type", "effective_from")
        verbose_name = _("corporate tax rate")
        verbose_name_plural = _("corporate tax rates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("jurisdiction", "rate_type", "effective_from"),
                name="corptax_rate_unique_start",
            ),
            models.CheckConstraint(
                condition=models.Q(jurisdiction__in=Jurisdiction.values),
                name="corptax_rate_jurisdiction_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(rate_type__in=RateType.values),
                name="corptax_rate_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__gte=0, rate__lte=100), name="corptax_rate_range"
            ),
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="corptax_rate_dates_ordered",
            ),
            models.CheckConstraint(
                condition=models.Q(business_limit__isnull=True)
                | (models.Q(rate_type="small_business") & models.Q(business_limit__gte=0)),
                name="corptax_rate_limit_on_small_business",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.jurisdiction} {self.rate_type} {self.rate}% from {self.effective_from}"


PERCENT_DIGITS = 5
PERCENT_PLACES = 2


def percent_field(label: Any, default: str | None = None, **kwargs: Any) -> Any:
    from decimal import Decimal

    return models.DecimalField(
        label,
        max_digits=PERCENT_DIGITS,
        decimal_places=PERCENT_PLACES,
        default=Decimal(default) if default is not None else None,
        **kwargs,
    )


class TaxProfile(AuditedModel, OrgOwnedModel):
    """The organisation's corporate tax profile (module docstring)."""

    ccpc = models.BooleanField(_("Canadian-controlled private corporation (CCPC)"), default=True)
    business_limit_share = percent_field(_("share of the business limit (%)"), "100.00")
    business_limit_reduction = percent_field(
        _("business limit reduction (%)"),
        "0.00",
        help_text=_("Grind for taxable capital over $10M or passive income over $50,000."),
    )
    associated_group_note = models.CharField(_("associated group note"), max_length=500, blank=True)
    first_tax_year_start = models.DateField(
        _("first day of a short first tax year"), null=True, blank=True
    )
    expense_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("income tax expense account"),
    )
    payable_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("income tax payable account"),
    )

    class Meta:
        verbose_name = _("corporate tax profile")
        verbose_name_plural = _("corporate tax profiles")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(deleted_at__isnull=True),
                name="corptax_profile_one_per_org",
            ),
            models.CheckConstraint(
                condition=models.Q(business_limit_share__gte=0, business_limit_share__lte=100),
                name="corptax_profile_share_range",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    business_limit_reduction__gte=0, business_limit_reduction__lte=100
                ),
                name="corptax_profile_reduction_range",
            ),
        ]

    def __str__(self) -> str:
        return self.audit_label()

    def audit_label(self) -> str:
        return str(_("Corporate tax profile"))


class ProvinceAllocation(AuditedModel, OrgOwnedModel):
    """A province of permanent establishment and its share of taxable income (module docstring)."""

    profile = models.ForeignKey(
        TaxProfile,
        on_delete=models.PROTECT,
        related_name="allocations",
        verbose_name=_("tax profile"),
    )
    province = models.CharField(_("province"), max_length=2, choices=Jurisdiction.choices)
    percent = percent_field(_("allocation (%)"))

    class Meta:
        ordering = ("province",)
        verbose_name = _("province allocation")
        verbose_name_plural = _("province allocations")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("profile", "province"),
                condition=models.Q(deleted_at__isnull=True),
                name="corptax_allocation_one_per_province",
            ),
            models.CheckConstraint(
                condition=models.Q(percent__gt=0, percent__lte=100),
                name="corptax_allocation_percent_range",
            ),
            models.CheckConstraint(
                condition=~models.Q(province="CA") & models.Q(province__in=Jurisdiction.values),
                name="corptax_allocation_province_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.audit_label()

    def audit_label(self) -> str:
        return f"{self.province} {self.percent} %"


class VersionStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    CONFIRMED = "confirmed", _("Confirmed")


def money(label: Any, *, signed: bool = False, **kwargs: Any) -> Any:
    from decimal import Decimal

    return models.DecimalField(
        label,
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        default=Decimal("0.00"),
        **kwargs,
    )


class TaxComputation(AuditedModel, OrgOwnedModel):
    """The corporate tax computation of one tax year (module docstring)."""

    audit_exclude: ClassVar[frozenset[str]] = frozenset(
        {
            "last_number",
            "stale_reason",
            "marked_stale_at",
            "checked_ledger_version",
            "checked_cca_version",
            "checked_at",
        }
    )

    tax_year = models.PositiveSmallIntegerField(_("tax year"))
    year_start = models.DateField(_("first day of the tax year"))
    year_end = models.DateField(_("last day of the tax year"))
    loss_to_apply = models.DecimalField(
        _("non-capital loss to apply"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
        help_text=_("Empty: the most that can be applied."),
    )
    last_number = models.PositiveIntegerField(_("last version number"), default=0)
    confirmed_version = models.ForeignKey(
        "corptax.TaxComputationVersion",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("confirmed version"),
    )
    stale_reason = models.CharField(_("out of date because"), max_length=200, blank=True)
    marked_stale_at = models.DateTimeField(_("marked out of date at"), null=True, blank=True)
    # G-08-T11: the ledger and CCA versions at which the latest version's figures were last
    # computed (a recompute that changes nothing keeps the version and moves these on).
    checked_ledger_version = models.CharField(
        _("ledger version checked"), max_length=200, blank=True, db_default=""
    )
    checked_cca_version = models.PositiveIntegerField(
        _("CCA data version checked"), default=0, db_default=0
    )
    checked_at = models.DateTimeField(_("last computed at"), null=True, blank=True)

    class Meta:
        ordering = ("-tax_year",)
        verbose_name = _("corporate tax computation")
        verbose_name_plural = _("corporate tax computations")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "tax_year"),
                condition=models.Q(deleted_at__isnull=True),
                name="corptax_computation_one_per_year",
            ),
            models.CheckConstraint(
                condition=models.Q(year_start__lte=models.F("year_end")),
                name="corptax_computation_dates_ordered",
            ),
            models.CheckConstraint(
                condition=models.Q(loss_to_apply__isnull=True) | models.Q(loss_to_apply__gte=0),
                name="corptax_computation_loss_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_year__gte=1900, tax_year__lte=2999),
                name="corptax_computation_tax_year_range",
            ),
        ]

    def __str__(self) -> str:
        return self.audit_label()

    def audit_label(self) -> str:
        return str(_("Corporate tax, tax year %(year)s") % {"year": self.tax_year})


class TaxComputationVersion(OrgOwnedModel):
    """One computed version of a tax year's computation (module docstring)."""

    computation = models.ForeignKey(
        TaxComputation,
        on_delete=models.PROTECT,
        related_name="versions",
        verbose_name=_("computation"),
    )
    number = models.PositiveIntegerField(_("version"))
    status = models.CharField(
        _("status"), max_length=10, choices=VersionStatus.choices, default=VersionStatus.DRAFT
    )
    inputs = models.JSONField(_("inputs snapshot"), default=dict)
    steps = models.JSONField(_("step results"), default=dict)
    net_income_for_tax = money(_("net income for tax"))
    taxable_income = money(_("taxable income"))
    federal_tax = money(_("federal tax"))
    provincial_tax = money(_("provincial tax"))
    total_tax = money(_("total tax"))
    paid = money(_("instalments and credits paid"))
    balance = money(_("balance owing (refund when negative)"))
    loss_created = money(_("non-capital loss of the year"))
    ledger_version = models.CharField(_("ledger version"), max_length=200)
    cca_feed_version = models.PositiveIntegerField(_("CCA data version"), default=0)
    computed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("computed by"),
    )
    confirmed_at = models.DateTimeField(_("confirmed at"), null=True, blank=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("confirmed by"),
    )
    provision_journal = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("provision journal"),
    )
    provision_amount = money(_("provision posted (difference from the last confirmed)"))

    class Meta:
        ordering = ("-number",)
        verbose_name = _("corporate tax computation version")
        verbose_name_plural = _("corporate tax computation versions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("computation", "number"), name="corptax_version_unique_number"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=VersionStatus.values),
                name="corptax_version_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="confirmed") | models.Q(confirmed_at__isnull=False),
                name="corptax_version_confirmed_has_time",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.computation_id} v{self.number} ({self.status})"

    @property
    def is_confirmed(self) -> bool:
        return self.status == VersionStatus.CONFIRMED

    def refuse_change(self) -> CorptaxError:
        return CorptaxError.on(
            "status",
            _("Version %(number)s is confirmed and can't change: recompute to make a new version.")
            % {"number": self.number},
            "tax.corporate.version_confirmed",
        )

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None:
            stored = (
                type(self)._base_manager.filter(pk=self.pk).values_list("status", flat=True).first()
            )
            if stored == VersionStatus.CONFIRMED:
                raise self.refuse_change()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        if self.is_confirmed:
            raise self.refuse_change()
        return super().delete(*args, **kwargs)

    def soft_delete(self) -> None:
        if self.is_confirmed:
            raise self.refuse_change()
        super().soft_delete()


class PaymentSource(models.TextChoices):
    MANUAL = "manual", _("Manual entry")
    TAX_PAYMENTS = "tax_payments", _("Tax payments (G-09)")


class InstalmentPayment(AuditedModel, OrgOwnedModel):
    """An instalment or credit paid toward a tax year (module docstring)."""

    tax_year = models.PositiveSmallIntegerField(_("tax year"))
    paid_on = models.DateField(_("paid on"))
    amount = models.DecimalField(_("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    reference = models.CharField(_("reference"), max_length=120, blank=True)
    source = models.CharField(
        _("source"), max_length=14, choices=PaymentSource.choices, default=PaymentSource.MANUAL
    )

    class Meta:
        ordering = ("tax_year", "paid_on", "id")
        verbose_name = _("instalment paid")
        verbose_name_plural = _("instalments paid")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="corptax_payment_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(source__in=PaymentSource.values),
                name="corptax_payment_source_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_year__gte=1900, tax_year__lte=2999),
                name="corptax_payment_tax_year_range",
            ),
        ]

    def __str__(self) -> str:
        return self.audit_label()

    def audit_label(self) -> str:
        return str(
            _("Instalment of %(amount)s on %(day)s")
            % {"amount": f"{self.amount:.2f}", "day": self.paid_on.isoformat()}
        )


class ProposalStatus(models.TextChoices):
    PENDING = "pending", _("Pending")
    ACCEPTED = "accepted", _("Accepted")
    REJECTED = "rejected", _("Rejected")


class RateProposal(AuditedModel, OrgOwnedModel):
    """A proposed rate override waiting for the platform owner (module docstring)."""

    practice = models.ForeignKey(
        "tenancy.Practice",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("practice"),
    )
    jurisdiction = models.CharField(_("jurisdiction"), max_length=2, choices=Jurisdiction.choices)
    rate_type = models.CharField(_("rate type"), max_length=16, choices=RateType.choices)
    rate = models.DecimalField(_("rate (%)"), max_digits=7, decimal_places=4)
    business_limit = models.DecimalField(
        _("business limit"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)
    note = models.CharField(_("why (source)"), max_length=1000)
    status = models.CharField(
        _("status"), max_length=10, choices=ProposalStatus.choices, default=ProposalStatus.PENDING
    )
    decided_at = models.DateTimeField(_("decided at"), null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("decided by"),
    )
    decision_note = models.CharField(_("decision note"), max_length=500, blank=True)
    rate_row = models.ForeignKey(
        CorporateTaxRate,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("rate added"),
    )

    class Meta:
        ordering = ("-created_at",)
        verbose_name = _("rate proposal")
        verbose_name_plural = _("rate proposals")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=ProposalStatus.values),
                name="corptax_proposal_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__gte=0, rate__lte=100), name="corptax_proposal_rate_range"
            ),
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="corptax_proposal_dates_ordered",
            ),
        ]

    def __str__(self) -> str:
        return self.audit_label()

    def audit_label(self) -> str:
        return f"{self.jurisdiction} {self.rate_type} {self.rate}% from {self.effective_from}"


__all__ = [
    "PROVINCES",
    "ProposalStatus",
    "RateProposal",
    "InstalmentPayment",
    "PaymentSource",
    "TaxComputation",
    "TaxComputationVersion",
    "VersionStatus",
    "CorporateTaxRate",
    "CorptaxError",
    "Jurisdiction",
    "ProvinceAllocation",
    "RateType",
    "TaxProfile",
]
