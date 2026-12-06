"""Practice management models (Phase 4, component O).

Every table here is a practice's own record (``PracticeOwnedModel``, O-01-T02): it belongs to one
practice, is read through the practice API (``/api/v1/practice/…``) and is never part of an
organisation's books, even when it names an organisation the practice serves.

- ``PracticeSettings`` (O-01-T02) — one row per practice: its **billing organisation**, the
  organisation whose books are the practice's own (the practice keeps its books in Numo9 as an
  organisation it serves). Services take their sales tax codes from it (O-01-T05) and engagements
  are invoiced in it (O-02-T10). Empty until the practice sets it up.
- ``ServiceCategory`` / ``Service`` (O-01-T03) — the services the practice sells to the
  organisations it serves: name, code, description, category, billing type (one-off, monthly,
  quarterly, annual, per unit with its unit label), default sales tax code (a code *key* of the
  billing organisation's tax table, ``sales.ON.standard`` — its version is resolved on the
  document date, G-01), portal-visible flag, deliverables checklist (``deliverables.py``) and
  ``archived_at`` (archived services can't be bought but stay on historical engagements). Prices
  are separate, effective-dated rows (``ServicePrice``, O-01-T04).
"""

from __future__ import annotations

from typing import ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import Organisation, PracticeAssignment, PracticeOwnedModel

from .deliverables import validate_deliverables


class PracticeSettings(AuditedModel, PracticeOwnedModel):
    billing_organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("billing organisation"),
        help_text=_(
            "The organisation whose books are the practice's own: services take their tax codes "
            "from it and engagements are invoiced in it."
        ),
    )

    class Meta:
        verbose_name = _("practice settings")
        verbose_name_plural = _("practice settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=["practice"], name="practice_settings_one_per_practice"),
        ]

    def __str__(self) -> str:
        return f"{self.practice} settings"

    def clean(self) -> None:
        if self.billing_organisation_id is None:
            return
        served = PracticeAssignment.objects.filter(
            practice_id=self.practice_id,
            organisation_id=self.billing_organisation_id,
            active=True,
        ).exists()
        if not served:
            raise ValidationError(
                {
                    "billing_organisation": ValidationError(
                        _("Choose an organisation this practice serves."),
                        code="practice.settings.billing_not_served",
                    )
                }
            )


# ---- service catalogue (O-01-T03) --------------------------------------------------------------


class BillingType(models.TextChoices):
    ONE_OFF = "one_off", _("One-off")
    MONTHLY = "monthly", _("Monthly")
    QUARTERLY = "quarterly", _("Quarterly")
    ANNUAL = "annual", _("Annual")
    PER_UNIT = "per_unit", _("Per unit")


#: Billing types that recur on a calendar period (O-02-T09 creates one engagement per period).
RECURRING_BILLING = frozenset({BillingType.MONTHLY, BillingType.QUARTERLY, BillingType.ANNUAL})

_ALIVE = models.Q(deleted_at__isnull=True)


class ServiceCategory(AuditedModel, PracticeOwnedModel):
    """A practice's own grouping of services (Bookkeeping, Tax filings, Year-end…)."""

    name = models.CharField(_("name"), max_length=80)
    sort = models.PositiveSmallIntegerField(_("order"), default=0)

    class Meta:
        ordering = ("sort", "name")
        verbose_name = _("service category")
        verbose_name_plural = _("service categories")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "practice",
                Lower("name"),
                condition=_ALIVE,
                name="practice_category_name_unique",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Service(AuditedModel, PracticeOwnedModel):
    name = models.CharField(_("name"), max_length=120)
    code = models.CharField(
        _("code"), max_length=20, help_text=_("Short reference, unique in the practice: SVC-001.")
    )
    description = models.TextField(_("description"), max_length=1000, blank=True)
    category = models.ForeignKey(
        ServiceCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="services",
        verbose_name=_("category"),
    )
    billing_type = models.CharField(
        _("billing"), max_length=12, choices=BillingType.choices, default=BillingType.ONE_OFF
    )
    unit_label = models.CharField(
        _("unit"),
        max_length=40,
        blank=True,
        help_text=_("What one unit is when billed per unit: employee, slip, hour."),
    )
    default_tax_code = models.CharField(
        _("tax code"),
        max_length=60,
        help_text=_("A sales tax code of the practice's billing organisation: sales.ON.standard."),
    )
    portal_visible = models.BooleanField(
        _("clients can buy it in the portal"), default=False, db_default=False
    )
    deliverables = models.JSONField(_("deliverables checklist"), default=list, blank=True)
    #: The starter-set entry this service was created from (O-01-T09): re-seeding skips it.
    seed_key = models.CharField(_("starter service"), max_length=40, blank=True, editable=False)
    archived_at = models.DateTimeField(_("archived at"), null=True, blank=True)

    class Meta:
        ordering = ("name",)
        verbose_name = _("service")
        verbose_name_plural = _("services")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "practice", Lower("code"), condition=_ALIVE, name="practice_service_code_unique"
            ),
            models.UniqueConstraint(
                fields=["practice", "seed_key"],
                condition=_ALIVE & ~models.Q(seed_key=""),
                name="practice_service_seed_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(billing_type__in=BillingType.values),
                name="practice_service_billing_valid",
            ),
            # Per-unit billing names its unit; other billing types have none.
            models.CheckConstraint(
                condition=(models.Q(billing_type=BillingType.PER_UNIT) & ~models.Q(unit_label=""))
                | (~models.Q(billing_type=BillingType.PER_UNIT) & models.Q(unit_label="")),
                name="practice_service_unit_label",
            ),
            models.CheckConstraint(
                condition=models.Q(default_tax_code__startswith="sales."),
                name="practice_service_sales_tax_code",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["practice", "archived_at"], name="practice_service_live_idx"),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_archived(self) -> bool:
        return self.archived_at is not None

    @property
    def is_recurring(self) -> bool:
        return self.billing_type in RECURRING_BILLING

    def clean(self) -> None:
        errors: dict[str, ValidationError] = {}
        self.name = " ".join((self.name or "").split())
        self.code = (self.code or "").strip().upper()
        if not self.name:
            errors["name"] = ValidationError(
                _("Give the service a name."), code="practice.service.name_required"
            )
        if not self.code:
            errors["code"] = ValidationError(
                _("Give the service a code."), code="practice.service.code_required"
            )
        if self.billing_type == BillingType.PER_UNIT:
            self.unit_label = " ".join((self.unit_label or "").split())
            if not self.unit_label:
                errors["unit_label"] = ValidationError(
                    _("Say what one unit is (employee, slip, hour…)."),
                    code="practice.service.unit_required",
                )
        else:
            self.unit_label = ""
        try:
            self.deliverables = validate_deliverables(self.deliverables)
        except ValidationError as error:
            errors["deliverables"] = error
        if errors:
            raise ValidationError(errors)
