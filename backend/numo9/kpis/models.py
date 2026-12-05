"""Management KPIs (H-13).

``KpiCostAccount`` (H-13-T03, edited through H-13-T07) — the organisation's **cost-account
mapping**: which general-ledger accounts are **fixed costs** and which are **variable costs**
besides cost of sales, for the ``fixed_costs`` and ``variable_costs`` data sources. A row names
either one account (a parent account includes its sub-accounts) or an account **group** — an
expense sub-type such as ``amortisation`` (every account of that sub-type). An account or a
sub-type is fixed or variable, never both (one live row per organisation and account / sub-type).
Removed rows are soft-deleted; every change is audited.

``KpiDefinition`` and ``KpiThreshold`` (H-13-T04) — see their docstrings.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

#: The expense sub-types an account group may name (``ledger.AccountSubtype``).
COST_SUBTYPES = ("cost_of_sales", "operating_expense", "amortisation", "other_expense")


class CostKind(models.TextChoices):
    FIXED = "fixed", _("Fixed cost")
    VARIABLE = "variable", _("Variable cost")


class KpiCostAccount(AuditedModel, OrgOwnedModel):
    """One account or account group mapped as a fixed or variable cost (module docstring)."""

    kind = models.CharField(_("cost kind"), max_length=8, choices=CostKind.choices)
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("account"),
    )
    subtype = models.CharField(
        _("account group (sub-type)"),
        max_length=32,
        blank=True,
        default="",
        choices=[(s, s) for s in COST_SUBTYPES],
    )

    class Meta:
        ordering = ("kind", "subtype", "account__code")
        verbose_name = _("KPI cost account")
        verbose_name_plural = _("KPI cost accounts")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=CostKind.values), name="kpis_costaccount_kind_valid"
            ),
            # Exactly one of: an account, or an account group (sub-type).
            models.CheckConstraint(
                condition=(models.Q(account__isnull=False) & models.Q(subtype=""))
                | (models.Q(account__isnull=True) & models.Q(subtype__in=COST_SUBTYPES)),
                name="kpis_costaccount_account_or_group",
            ),
            models.UniqueConstraint(
                fields=("organisation", "account"),
                condition=models.Q(deleted_at__isnull=True, account__isnull=False),
                name="kpis_costaccount_one_per_account",
            ),
            models.UniqueConstraint(
                fields=("organisation", "subtype"),
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(subtype=""),
                name="kpis_costaccount_one_per_group",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind}: {self.account_id or self.subtype}"

    def audit_label(self) -> str:
        return str(_("KPI cost account"))


class KpiUnit(models.TextChoices):
    PERCENT = "percent", _("Percent")
    RATIO = "ratio", _("Ratio (×)")
    DAYS = "days", _("Days")
    UNITS = "units", _("Units")
    CURRENCY = "currency", _("Currency")


class KpiDirection(models.TextChoices):
    HIGHER_BETTER = "higher_better", _("Higher is better")
    LOWER_BETTER = "lower_better", _("Lower is better")


class KpiDefinition(models.Model):
    """One management KPI (H-13-T04): its formula in the Formula Registry and the data sources
    bound to the formula's inputs (``numo9.kpis.registry`` — declared specs are seeded here).

    A **platform model** (allow-listed in ``tenancy.checks``): the catalogue of KPIs is the same
    for every organisation; organisations differ by the formula version that resolves for them
    (client formulas, ADR-0014 §3), their thresholds and their cost-account mapping.

    - ``key`` — ``kpi.<group>.<name>`` (unique); ``group`` / ``section`` / ``position`` — where
      the tile shows; ``name`` / ``description`` — English source text, translated on display;
    - ``formula_key`` — the Formula Registry key (resolved per organisation and date);
    - ``bindings`` — ``{input name: data-source code}``, codes of the fixed catalogue only;
    - ``unit`` / ``decimals`` — how the value shows; ``direction`` — higher or lower is better
      (threshold colouring and the change's sign);
    - ``is_default`` — part of Numo9's starter set (seeded; display fields refreshed by the seed);
      ``active`` — shown on the dashboard.
    """

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    key = models.CharField(_("key"), max_length=120, unique=True)
    group = models.CharField(_("group"), max_length=32)
    section = models.CharField(_("section"), max_length=32)
    position = models.PositiveSmallIntegerField(_("position"), default=0)
    name = models.CharField(_("name"), max_length=120)
    description = models.TextField(_("description"), blank=True)
    formula_key = models.CharField(_("formula key"), max_length=120)
    bindings = models.JSONField(_("data-source bindings"), default=dict)
    unit = models.CharField(_("display unit"), max_length=10, choices=KpiUnit.choices)
    decimals = models.PositiveSmallIntegerField(_("decimals"), default=2)
    direction = models.CharField(_("direction"), max_length=14, choices=KpiDirection.choices)
    is_default = models.BooleanField(_("Numo9 default"), default=False)
    active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("group", "position", "key")
        verbose_name = _("KPI definition")
        verbose_name_plural = _("KPI definitions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(unit__in=KpiUnit.values), name="kpis_definition_unit_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(direction__in=KpiDirection.values),
                name="kpis_definition_direction_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(decimals__lte=4), name="kpis_definition_decimals_valid"
            ),
        ]

    def __str__(self) -> str:
        return self.key

    @property
    def higher_is_better(self) -> bool:
        return self.direction == KpiDirection.HIGHER_BETTER

    def clean(self) -> None:
        from .registry import KpiRegistryError, KpiSpec, check_spec

        try:
            check_spec(
                KpiSpec(
                    self.key, self.group, self.section, self.name, self.description,
                    self.formula_key, dict(self.bindings or {}), self.unit, self.decimals,
                    self.direction, self.position,
                )
            )  # fmt: skip
        except KpiRegistryError as error:
            raise ValidationError(str(error), code="kpis.definition_invalid") from None


class KpiThreshold(AuditedModel, OrgOwnedModel):
    """An organisation's target and alert level for one KPI (H-13-T04).

    For a higher-is-better KPI the value is **On target** at or above ``target``, **Alert** at or
    below ``alert`` (so ``alert`` < ``target``) and **Watch** in between; mirrored for a
    lower-is-better KPI (``alert`` > ``target``). The order is checked by the service
    (``numo9.kpis.thresholds``) because it depends on the KPI's direction. One live threshold per
    organisation and KPI; audited.
    """

    kpi = models.ForeignKey(
        KpiDefinition,
        on_delete=models.PROTECT,
        related_name="thresholds",
        verbose_name=_("KPI"),
    )
    target = models.DecimalField(_("target"), max_digits=18, decimal_places=4)
    alert = models.DecimalField(_("alert level"), max_digits=18, decimal_places=4)

    class Meta:
        ordering = ("kpi__group", "kpi__position")
        verbose_name = _("KPI threshold")
        verbose_name_plural = _("KPI thresholds")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "kpi"),
                condition=models.Q(deleted_at__isnull=True),
                name="kpis_threshold_one_per_kpi",
            ),
            models.CheckConstraint(
                condition=~models.Q(target=models.F("alert")),
                name="kpis_threshold_alert_differs",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kpi_id}: {self.target} / {self.alert}"

    def audit_label(self) -> str:
        return str(_("KPI threshold"))

    def status(self, value: Decimal | None) -> str | None:
        """``on_target`` / ``watch`` / ``alert`` for ``value`` (None: no value)."""
        if value is None:
            return None
        target, alert = Decimal(self.target), Decimal(self.alert)
        if self.kpi.higher_is_better:
            if value >= target:
                return "on_target"
            return "alert" if value <= alert else "watch"
        if value <= target:
            return "on_target"
        return "alert" if value >= alert else "watch"
