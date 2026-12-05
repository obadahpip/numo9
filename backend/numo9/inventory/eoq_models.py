"""EOQ parameters and settings (H-11-T07), imported at the end of ``numo9.inventory.models``.

``EoqParameters`` — what the EOQ engine (``numo9.inventory.eoq``) needs for one item, at one
location or for every location (``location`` empty — a location's own row wins):

- **D** ``annual_demand`` (units/year, ≥ 0) with ``demand_source`` manual or derived (H-11-T08:
  H-10 velocity × 365); ``demand_sigma`` — σ of daily demand (units/day, ≥ 0), derived from H-10
  or typed, read by the safety-stock formula;
- **S** ``ordering_cost`` (CAD per order, ≥ 0);
- **H** ``holding_cost`` with ``holding_mode``: an **amount** (CAD per unit per year) or a
  **percent** of the item's current unit cost per year — must be above 0 when set (§3.5: an EOQ
  needs a holding cost);
- ``service_level`` (%, 50 – 99.99) → z = norm_ppf(service level) for the safety stock;
  ``safety_stock`` — a typed safety stock (units) used instead of the formula;
- ``lead_time_days`` — overrides the preferred supplier's lead time (else the organisation default,
  flagged);
- ``derived_at`` / ``derivation`` — when and from what the derived values came (window, velocity,
  σ, supplier, cost).

Empty values fall back to ``EoqSettings`` (organisation defaults) — except D (no demand: no
suggestion, explained). One live row per item × location (an empty location counts as one
value). Quantities in the item's base unit. Audited.

``EoqSettings`` — one per organisation: default lead time (days), service level (%), ordering
cost, holding cost (% of unit cost a year), the H-10 window D and σ are derived over, **auto-draft**
(the H-07 nightly evaluator creates draft POs — drafts only, never submitted) and the weekly
reorder digest switch with the day it last ran (H-11-T16).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

from .models import QTY_DIGITS, QTY_PLACES, InventoryError, Location

PARAM_DIGITS = 18
PARAM_PLACES = 4
SERVICE_MIN = Decimal(50)
SERVICE_MAX = Decimal("99.99")
DERIVE_WINDOWS = (90, 180, 365)
MAX_LEAD_TIME_DAYS = 730


class DemandSource(models.TextChoices):
    MANUAL = "manual", _("Typed")
    DERIVED = "derived", _("Derived from sales history")


class HoldingMode(models.TextChoices):
    AMOUNT = "amount", _("Amount per unit per year")
    PERCENT = "percent", _("Percent of unit cost per year")


def _param(name: Any, **extra: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(name, max_digits=PARAM_DIGITS, decimal_places=PARAM_PLACES, **extra)


class EoqParameters(AuditedModel, OrgOwnedModel):
    """See the module docstring."""

    item = models.ForeignKey(
        "items.Item",
        on_delete=models.CASCADE,
        related_name="eoq_parameters",
        verbose_name=_("item"),
    )
    location = models.ForeignKey(
        Location,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eoq_parameters",
        verbose_name=_("location"),
    )
    annual_demand = _param(_("annual demand (D)"), null=True, blank=True)
    demand_source = models.CharField(
        _("demand source"),
        max_length=10,
        choices=DemandSource.choices,
        default=DemandSource.MANUAL,
        db_default=DemandSource.MANUAL,
    )
    demand_sigma = _param(_("σ of daily demand"), null=True, blank=True)
    ordering_cost = _param(_("ordering cost (S)"), null=True, blank=True)
    holding_mode = models.CharField(
        _("holding cost as"),
        max_length=10,
        choices=HoldingMode.choices,
        default=HoldingMode.PERCENT,
        db_default=HoldingMode.PERCENT,
    )
    holding_cost = _param(_("holding cost (H)"), null=True, blank=True)
    service_level = models.DecimalField(
        _("service level (%)"), max_digits=5, decimal_places=2, null=True, blank=True
    )
    safety_stock = models.DecimalField(
        _("safety stock (typed)"),
        max_digits=QTY_DIGITS,
        decimal_places=QTY_PLACES,
        null=True,
        blank=True,
    )
    lead_time_days = models.PositiveIntegerField(_("lead time (days)"), null=True, blank=True)
    derived_at = models.DateTimeField(_("derived at"), null=True, blank=True)
    derivation = models.JSONField(_("derivation"), default=dict, blank=True)

    audit_exclude = frozenset({"derivation"})

    class Meta:
        ordering = ("item_id", "location_id")
        verbose_name = _("EOQ parameters")
        verbose_name_plural = _("EOQ parameters")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("item", "location"),
                condition=models.Q(deleted_at__isnull=True),
                nulls_distinct=False,
                name="inventory_eoqparameters_item_location",
            ),
            models.CheckConstraint(
                condition=(
                    (models.Q(annual_demand__isnull=True) | models.Q(annual_demand__gte=0))
                    & (models.Q(demand_sigma__isnull=True) | models.Q(demand_sigma__gte=0))
                    & (models.Q(ordering_cost__isnull=True) | models.Q(ordering_cost__gte=0))
                    & (models.Q(holding_cost__isnull=True) | models.Q(holding_cost__gte=0))
                    & (models.Q(safety_stock__isnull=True) | models.Q(safety_stock__gte=0))
                ),
                name="inventory_eoqparameters_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(service_level__isnull=True)
                | models.Q(service_level__gte=SERVICE_MIN, service_level__lte=SERVICE_MAX),
                name="inventory_eoqparameters_service_level",
            ),
            models.CheckConstraint(
                condition=models.Q(demand_source__in=DemandSource.values)
                & models.Q(holding_mode__in=HoldingMode.values),
                name="inventory_eoqparameters_choices_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(lead_time_days__isnull=True)
                | models.Q(lead_time_days__lte=MAX_LEAD_TIME_DAYS),
                name="inventory_eoqparameters_lead_time",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "item"), name="inventory_eoqparams_item_idx"),
        ]

    def __str__(self) -> str:
        return f"EOQ {self.item_id} @ {self.location_id or '*'}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
        super().save(*args, **kwargs)

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        item = self.item if self.item_id is not None else None
        if item is not None:
            if item.organisation_id != self.organisation_id:
                refuse("item", _("Choose an item of this organisation."), "inventory.eoq.item")
            elif not item.is_tracked:
                refuse(
                    "item",
                    _("%(item)s isn't tracked stock: only tracked items have EOQ parameters.")
                    % {"item": item.code},
                    "inventory.eoq.not_tracked",
                )
        location = self.location if self.location_id is not None else None
        if location is not None and location.organisation_id != self.organisation_id:
            refuse(
                "location", _("Choose a location of this organisation."), "inventory.eoq.location"
            )
        for name, label in (
            ("annual_demand", _("Annual demand")),
            ("demand_sigma", _("The σ of daily demand")),
            ("ordering_cost", _("The ordering cost")),
            ("safety_stock", _("The safety stock")),
        ):
            value = getattr(self, name)
            if value is not None and Decimal(value) < 0:
                refuse(
                    name,
                    _("%(field)s can't be negative.") % {"field": label},
                    "inventory.eoq.negative",
                )
        if self.holding_cost is not None and Decimal(self.holding_cost) <= 0:
            refuse(
                "holding_cost",
                _(
                    "The holding cost must be above 0: the EOQ divides by it. Enter the yearly "
                    "cost of keeping one unit, or a percentage of its cost."
                ),
                "inventory.eoq.holding_zero",
            )
        if self.service_level is not None and not (
            SERVICE_MIN <= Decimal(self.service_level) <= SERVICE_MAX
        ):
            refuse(
                "service_level",
                _("Enter a service level between 50 and 99.99 %."),
                "inventory.eoq.service_level",
            )
        if self.lead_time_days is not None and int(self.lead_time_days) > MAX_LEAD_TIME_DAYS:
            refuse(
                "lead_time_days",
                _("Enter a lead time of at most %(max)s days.") % {"max": MAX_LEAD_TIME_DAYS},
                "inventory.eoq.lead_time",
            )
        if errors:
            raise InventoryError(errors)


class EoqSettings(AuditedModel, OrgOwnedModel):
    """The organisation's EOQ defaults (module docstring)."""

    default_lead_time_days = models.PositiveIntegerField(
        _("default lead time (days)"), default=14, db_default=14
    )
    default_service_level = models.DecimalField(
        _("default service level (%)"),
        max_digits=5,
        decimal_places=2,
        default=Decimal(95),
        db_default=Decimal(95),
    )
    default_ordering_cost = _param(_("default ordering cost"), null=True, blank=True)
    default_holding_pct = models.DecimalField(
        _("default holding cost (percent of unit cost a year)"),
        max_digits=6,
        decimal_places=2,
        default=Decimal(25),
        db_default=Decimal(25),
    )
    derive_window = models.PositiveSmallIntegerField(
        _("history window for derived demand (days)"), default=365, db_default=365
    )
    auto_draft = models.BooleanField(
        _("auto-draft purchase orders"), default=False, db_default=False
    )
    digest_enabled = models.BooleanField(_("weekly reorder digest"), default=True, db_default=True)
    #: H-11-T16: the day the weekly digest last ran (once per ISO week).
    last_digest_on = models.DateField(_("reorder digest last sent"), null=True, blank=True)

    class Meta:
        verbose_name = _("EOQ settings")
        verbose_name_plural = _("EOQ settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(deleted_at__isnull=True),
                name="inventory_eoqsettings_one_per_org",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    default_lead_time_days__lte=MAX_LEAD_TIME_DAYS,
                    default_service_level__gte=SERVICE_MIN,
                    default_service_level__lte=SERVICE_MAX,
                    default_holding_pct__gt=0,
                    derive_window__in=DERIVE_WINDOWS,
                )
                & (
                    models.Q(default_ordering_cost__isnull=True)
                    | models.Q(default_ordering_cost__gte=0)
                ),
                name="inventory_eoqsettings_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"EOQ settings {self.organisation_id}"

    def audit_label(self) -> str:
        return str(_("EOQ settings"))
