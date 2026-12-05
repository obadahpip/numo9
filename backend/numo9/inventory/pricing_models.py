"""Margins & price optimisation (H-12), imported at the end of ``numo9.inventory.models``.

``VariableCostRule`` (H-12-T02) — a cost that varies with sales beyond COGS (freight-out,
commissions, payment processing, packaging, other), used by the margin service
(``numo9.inventory.margins``) to turn gross profit into **contribution margin**:

- **scope** — one ``item``, one ``category`` (and its sub-categories) or the whole ``organisation``;
- **basis** — a fixed ``amount`` per unit sold (organisation base currency), a percentage of
  revenue (``pct_revenue``) or a percentage of cost (``pct_cost``, the COGS of the units sold);
- **kind** — what the cost is. For each kind the **most specific** rule in force wins: the item's,
  else the nearest category's (a sub-category before its parent), else the organisation's. Rules of
  different kinds add up;
- **account** — optional mapping to the expense account the cost is booked to (informational: the
  margin view does not post anything);
- **effective_from … effective_to** (inclusive, open end allowed) — a sale counts the rules in
  force on its date. Two live rules of the same kind for the same scope never overlap in time
  (``clean`` refuses with the existing rule's dates).

Every change is audited (``AuditedModel``); deleting is a soft delete.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

from .models import InventoryError

RULE_DIGITS = 18
RULE_PLACES = 4
HUNDRED = Decimal(100)


class CostScope(models.TextChoices):
    ITEM = "item", _("Item")
    CATEGORY = "category", _("Category")
    ORGANISATION = "organisation", _("Organisation")


class CostBasisType(models.TextChoices):
    AMOUNT = "amount", _("Amount per unit")
    PCT_REVENUE = "pct_revenue", _("% of revenue")
    PCT_COST = "pct_cost", _("% of cost")


class VariableCostKind(models.TextChoices):
    FREIGHT_OUT = "freight_out", _("Freight-out")
    COMMISSION = "commission", _("Commissions")
    PAYMENT_PROCESSING = "payment_processing", _("Payment processing")
    PACKAGING = "packaging", _("Packaging")
    OTHER = "other", _("Other variable cost")


#: Precedence of the scopes, most specific first.
SCOPE_ORDER = (CostScope.ITEM, CostScope.CATEGORY, CostScope.ORGANISATION)


def _date_label(day: Any) -> str:
    return day.isoformat() if day is not None else str(_("no end date"))


class VariableCostRule(AuditedModel, OrgOwnedModel):
    """See the module docstring."""

    scope = models.CharField(_("scope"), max_length=12, choices=CostScope.choices)
    item = models.ForeignKey(
        "items.Item",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("item"),
    )
    category = models.ForeignKey(
        "items.ItemCategory",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("category"),
    )
    kind = models.CharField(_("kind"), max_length=20, choices=VariableCostKind.choices)
    name = models.CharField(_("name"), max_length=80, blank=True)
    basis = models.CharField(_("type"), max_length=12, choices=CostBasisType.choices)
    value = models.DecimalField(_("value"), max_digits=RULE_DIGITS, decimal_places=RULE_PLACES)
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("expense account"),
    )
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)

    class Meta:
        ordering = ("kind", "scope", "effective_from")
        verbose_name = _("variable cost rule")
        verbose_name_plural = _("variable cost rules")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(scope__in=CostScope.values),
                name="inventory_varcost_scope_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=VariableCostKind.values),
                name="inventory_varcost_kind_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(basis__in=CostBasisType.values),
                name="inventory_varcost_basis_valid",
            ),
            # The scope names exactly its target.
            models.CheckConstraint(
                condition=models.Q(scope="item", item__isnull=False, category__isnull=True)
                | models.Q(scope="category", item__isnull=True, category__isnull=False)
                | models.Q(scope="organisation", item__isnull=True, category__isnull=True),
                name="inventory_varcost_scope_target",
            ),
            models.CheckConstraint(
                condition=models.Q(value__gte=0)
                & (models.Q(basis="amount") | models.Q(value__lte=100)),
                name="inventory_varcost_value_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="inventory_varcost_range_valid",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "kind"), name="inventory_varcost_org_kind"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.basis} {self.value} ({self.scope})"

    def audit_label(self) -> str:
        return str(_("Variable cost rule: %(kind)s") % {"kind": self.get_kind_display()})

    @property
    def target_id(self) -> int | None:
        return self.item_id if self.scope == CostScope.ITEM else self.category_id

    def covers(self, day: Any) -> bool:
        return self.effective_from <= day and (
            self.effective_to is None or day <= self.effective_to
        )

    def cost(self, qty: Decimal, revenue: Decimal, cogs: Decimal) -> Decimal:
        """The rule's cost for units sold with their revenue and COGS (unrounded)."""
        if self.basis == CostBasisType.AMOUNT:
            return Decimal(self.value) * qty
        base = revenue if self.basis == CostBasisType.PCT_REVENUE else cogs
        return Decimal(self.value) * base / HUNDRED

    def _overlapping(self) -> VariableCostRule | None:
        others = (
            VariableCostRule._base_manager.filter(
                organisation_id=self.organisation_id,
                scope=self.scope,
                kind=self.kind,
                deleted_at__isnull=True,
            )
            .filter(item_id=self.item_id, category_id=self.category_id)  # type: ignore[misc]
            .exclude(pk=self.pk)
            .filter(
                models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=self.effective_from)
            )
        )
        if self.effective_to is not None:
            others = others.filter(effective_from__lte=self.effective_to)
        return others.order_by("effective_from").first()

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        if self.scope not in CostScope.values:
            refuse("scope", _("Choose item, category or organisation."), "inventory.varcost.scope")
        if self.kind not in VariableCostKind.values:
            refuse("kind", _("Choose the kind of cost."), "inventory.varcost.kind")
        if self.basis not in CostBasisType.values:
            refuse(
                "basis",
                _("Choose an amount per unit, a % of revenue or a % of cost."),
                "inventory.varcost.basis",
            )
        if self.scope == CostScope.ITEM:
            if self.item_id is None:
                refuse("item", _("Choose the item."), "inventory.varcost.item")
            elif self.item is not None and self.item.organisation_id != self.organisation_id:
                refuse("item", _("Choose an item of this organisation."), "inventory.varcost.item")
            self.category = None
        elif self.scope == CostScope.CATEGORY:
            if self.category_id is None:
                refuse("category", _("Choose the category."), "inventory.varcost.category")
            elif (
                self.category is not None and self.category.organisation_id != self.organisation_id
            ):
                refuse(
                    "category",
                    _("Choose a category of this organisation."),
                    "inventory.varcost.category",
                )
            self.item = None
        else:
            self.item = None
            self.category = None
        if self.account is not None and self.account.organisation_id != self.organisation_id:
            refuse(
                "account", _("Choose an account of this organisation."), "inventory.varcost.account"
            )
        if self.value is None or self.value < 0:
            refuse("value", _("Enter a value of zero or more."), "inventory.varcost.value")
        elif self.basis != CostBasisType.AMOUNT and self.value > HUNDRED:
            refuse("value", _("Enter a percentage between 0 and 100."), "inventory.varcost.value")
        if self.effective_from is None:
            refuse("effective_from", _("Enter the date the rule starts."), "inventory.varcost.from")
        elif self.effective_to is not None and self.effective_to < self.effective_from:
            refuse(
                "effective_to",
                _("The rule can't end before it starts: choose an end date on or after %(start)s.")
                % {"start": self.effective_from.isoformat()},
                "inventory.varcost.range",
            )
        if not errors:
            other = self._overlapping()
            if other is not None:
                refuse(
                    "effective_from",
                    _(
                        "A %(kind)s rule for the same scope is already in force from %(start)s "
                        "to %(end)s. End that rule first or choose dates that don't overlap."
                    )
                    % {
                        "kind": self.get_kind_display(),
                        "start": other.effective_from.isoformat(),
                        "end": _date_label(other.effective_to),
                    },
                    "inventory.varcost.overlap",
                )
        if errors:
            raise InventoryError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
        super().save(*args, **kwargs)


# ---- price scenarios (H-12-T05) ------------------------------------------------------------------


class ScenarioStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    APPLIED = "applied", _("Applied")
    DISCARDED = "discarded", _("Discarded")


class ScenarioSource(models.TextChoices):
    MANUAL = "manual", _("Created by hand")
    MARKDOWN = "markdown", _("Markdown from Movement & cover")


class ChangeType(models.TextChoices):
    PERCENT = "pct", _("Change by %")
    AMOUNT = "amount", _("Change by amount")
    TARGET_MARGIN = "target_margin", _("Target margin %")
    TARGET_PRICE = "target_price", _("Target price")


class Rounding(models.TextChoices):
    NONE = "none", _("To the cent")
    END_99 = "99", _("End in .99")
    END_95 = "95", _("End in .95")
    NICKEL = "05", _("To the nickel (.05)")
    WHOLE = "whole", _("Whole dollar")


#: Most lines one scenario holds (a bulk price-list update of a catalogue, H-12-T15).
MAX_SCENARIO_LINES = 5000
#: Elasticity accepted, either way (% volume change per 1 % price change).
MAX_ELASTICITY = Decimal("50")
PRICE_DIGITS = 18
PRICE_PLACES = 4


def _money_field(name: Any, **extra: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(name, max_digits=18, decimal_places=2, default=Decimal(0), **extra)


class PriceScenario(AuditedModel, OrgOwnedModel):
    """A what-if on selling prices (H-12-T05): items with a price change each, projected against
    a **baseline period** of actual sales (``numo9.inventory.price_scenarios``). A scenario never
    changes a price until it is **applied** (H-12-T08): applying writes effective-dated
    price-list prices and makes it ``applied``; a draft can be ``discarded``. Current prices come
    from ``price_list`` (the organisation's default list when created) in its ``currency``.
    ``totals`` caches the last projection's totals; ``projected_on`` is the day whose variable cost
    rules and costs it used. Audited."""

    name = models.CharField(_("name"), max_length=120)
    status = models.CharField(
        _("status"), max_length=10, choices=ScenarioStatus.choices, default=ScenarioStatus.DRAFT
    )
    source = models.CharField(
        _("created from"),
        max_length=10,
        choices=ScenarioSource.choices,
        default=ScenarioSource.MANUAL,
    )
    baseline_from = models.DateField(_("baseline from"))
    baseline_to = models.DateField(_("baseline to"))
    price_list = models.ForeignKey(
        "items.PriceList",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("price list"),
    )
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    notes = models.TextField(_("notes"), blank=True)
    projected_on = models.DateField(_("projected on"), null=True, blank=True)
    totals = models.JSONField(_("projected totals"), default=dict, blank=True)
    applied_price_list = models.ForeignKey(
        "items.PriceList",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("applied to price list"),
    )
    applied_from = models.DateField(_("applied from"), null=True, blank=True)
    applied_at = models.DateTimeField(_("applied at"), null=True, blank=True)
    applied_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("applied by"),
    )

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"totals", "projected_on"})

    class Meta:
        ordering = ("-created_at",)
        verbose_name = _("price scenario")
        verbose_name_plural = _("price scenarios")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=ScenarioStatus.values),
                name="inventory_scenario_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(baseline_to__gte=models.F("baseline_from")),
                name="inventory_scenario_baseline_valid",
            ),
            models.CheckConstraint(condition=~models.Q(name=""), name="inventory_scenario_name"),
            # An applied scenario says where and from when.
            models.CheckConstraint(
                condition=~models.Q(status="applied")
                | models.Q(applied_price_list__isnull=False, applied_from__isnull=False),
                name="inventory_scenario_applied_target",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def audit_label(self) -> str:
        return str(_("Price scenario %(name)s") % {"name": self.name})

    @property
    def is_draft(self) -> bool:
        return self.status == ScenarioStatus.DRAFT

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        self.name = " ".join((self.name or "").split())
        if not self.name:
            refuse("name", _("Give the scenario a name."), "inventory.scenario.name")
        if self.baseline_from is None or self.baseline_to is None:
            refuse("baseline_from", _("Choose the baseline period."), "inventory.scenario.baseline")
        elif self.baseline_to < self.baseline_from:
            refuse(
                "baseline_to",
                _("The baseline period ends before it starts."),
                "inventory.scenario.baseline",
            )
        if self.price_list is not None:
            if self.price_list.organisation_id != self.organisation_id:
                refuse(
                    "price_list",
                    _("Choose a price list of this organisation."),
                    "inventory.scenario.price_list",
                )
            else:
                self.currency = self.price_list.currency
        if errors:
            raise InventoryError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
        super().save(*args, **kwargs)


class PriceScenarioLine(OrgOwnedModel):
    """One item of a scenario (H-12-T05): its current price, the change asked (type and value),
    elasticity, rounding rule and optional **expected units** (an item without baseline sales),
    the baseline figures (units, revenue, COGS, variable costs, CM, landed unit cost) and the
    projection (price, units, revenue, COGS, variable costs, CM) with the guard-rail warnings —
    written by the projection engine (``numo9.inventory.price_scenarios``). One line per item."""

    scenario = models.ForeignKey(
        PriceScenario, on_delete=models.CASCADE, related_name="lines", verbose_name=_("scenario")
    )
    item = models.ForeignKey(
        "items.Item", on_delete=models.PROTECT, related_name="+", verbose_name=_("item")
    )
    current_price = models.DecimalField(
        _("current price"), max_digits=PRICE_DIGITS, decimal_places=PRICE_PLACES, null=True
    )
    change_type = models.CharField(
        _("change type"), max_length=14, choices=ChangeType.choices, default=ChangeType.PERCENT
    )
    change_value = models.DecimalField(
        _("change value"), max_digits=PRICE_DIGITS, decimal_places=PRICE_PLACES, default=Decimal(0)
    )
    elasticity = models.DecimalField(
        _("elasticity"), max_digits=9, decimal_places=4, default=Decimal(0)
    )
    rounding = models.CharField(
        _("rounding"), max_length=5, choices=Rounding.choices, default=Rounding.NONE
    )
    expected_units = models.DecimalField(
        _("expected units"), max_digits=18, decimal_places=6, null=True, blank=True
    )
    baseline_units = models.DecimalField(
        _("baseline units"), max_digits=18, decimal_places=6, default=Decimal(0)
    )
    baseline_revenue = _money_field(_("baseline revenue"))
    baseline_cogs = _money_field(_("baseline COGS"))
    baseline_variable_costs = _money_field(_("baseline variable costs"))
    baseline_cm = _money_field(_("baseline contribution margin"))
    unit_cost = models.DecimalField(
        _("landed unit cost"), max_digits=18, decimal_places=6, null=True, blank=True
    )
    projected_price = models.DecimalField(
        _("projected price"), max_digits=PRICE_DIGITS, decimal_places=PRICE_PLACES, null=True
    )
    projected_units = models.DecimalField(
        _("projected units"), max_digits=18, decimal_places=6, default=Decimal(0)
    )
    projected_revenue = _money_field(_("projected revenue"))
    projected_cogs = _money_field(_("projected COGS"))
    projected_variable_costs = _money_field(_("projected variable costs"))
    projected_cm = _money_field(_("projected contribution margin"))
    warnings = models.JSONField(_("warnings"), default=list, blank=True)

    public_id = None  # type: ignore[assignment]
    created_by = None
    deleted_at = None

    class Meta:
        ordering = ("scenario", "id")
        verbose_name = _("price scenario line")
        verbose_name_plural = _("price scenario lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("scenario", "item"), name="inventory_scenarioline_once"
            ),
            models.CheckConstraint(
                condition=models.Q(change_type__in=ChangeType.values),
                name="inventory_scenarioline_change_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(rounding__in=Rounding.values),
                name="inventory_scenarioline_rounding_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(elasticity__gte=-MAX_ELASTICITY, elasticity__lte=MAX_ELASTICITY),
                name="inventory_scenarioline_elasticity_range",
            ),
            models.CheckConstraint(
                condition=models.Q(expected_units__isnull=True) | models.Q(expected_units__gte=0),
                name="inventory_scenarioline_expected_units",
            ),
            models.CheckConstraint(
                condition=models.Q(projected_units__gte=0),
                name="inventory_scenarioline_units_floored",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.scenario_id}: {self.item_id} {self.change_type} {self.change_value}"

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        if self.item_id is not None and self.item.organisation_id != self.organisation_id:
            refuse("item", _("Choose an item of this organisation."), "inventory.scenario.item")
        if self.change_type not in ChangeType.values:
            refuse(
                "change_type",
                _("Choose + / − %, + / − amount, target margin % or target price."),
                "inventory.scenario.change_type",
            )
        value = self.change_value if self.change_value is not None else Decimal(0)
        if self.change_type == ChangeType.PERCENT and value <= -HUNDRED:
            refuse(
                "change_value",
                _("A price can't fall by 100 % or more."),
                "inventory.scenario.change_value",
            )
        if self.change_type == ChangeType.TARGET_MARGIN and not (-HUNDRED < value < HUNDRED):
            refuse(
                "change_value",
                _("Enter a target margin below 100 %."),
                "inventory.scenario.change_value",
            )
        if self.change_type == ChangeType.TARGET_PRICE and value < 0:
            refuse(
                "change_value",
                _("Enter a target price of zero or more."),
                "inventory.scenario.change_value",
            )
        if self.elasticity is None or abs(self.elasticity) > MAX_ELASTICITY:
            refuse(
                "elasticity",
                _("Enter an elasticity between −%(max)s and %(max)s (0 = units unchanged).")
                % {"max": MAX_ELASTICITY},
                "inventory.scenario.elasticity",
            )
        if self.rounding not in Rounding.values:
            refuse("rounding", _("Choose a rounding rule."), "inventory.scenario.rounding")
        if self.expected_units is not None and self.expected_units < 0:
            refuse(
                "expected_units",
                _("Enter expected units of zero or more."),
                "inventory.scenario.expected_units",
            )
        if errors:
            raise InventoryError(errors)
