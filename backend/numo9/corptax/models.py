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


__all__ = [
    "PROVINCES",
    "CorporateTaxRate",
    "CorptaxError",
    "Jurisdiction",
    "ProvinceAllocation",
    "RateType",
    "TaxProfile",
]
