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
