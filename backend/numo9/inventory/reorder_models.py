"""Reorder rules and low-stock alerts (H-07), imported at the end of ``numo9.inventory.models``.

``ReorderRule`` (H-07-T02) — how much of an item to keep at a location: the **reorder point**
(alert and suggest when the compared quantity falls below it; 0 = no alerts), the **reorder
quantity** (how much to order), an optional **max level** (order up to it: max − (on hand + on
order) when that is more than the reorder quantity), **use EOQ** (H-11's economic order quantity
instead of the reorder quantity — until the EOQ engine exists the reorder quantity is used and the
suggestion says so, ``numo9.inventory.suggestions``) and what the alert compares: **on hand**
(default) or **available** (on hand − reserved). One live rule per item × location; quantities in
the item's base unit; tracked items only. Every change is audited.

``LowStockAlert`` (H-07-T03) — an item × location below its reorder point; see
``numo9.inventory.reorder``.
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


class AlertBasis(models.TextChoices):
    """What a reorder rule compares with its reorder point."""

    ON_HAND = "on_hand", _("On hand")
    AVAILABLE = "available", _("Available (on hand − reserved)")


def _qty(name: Any, **extra: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(name, max_digits=QTY_DIGITS, decimal_places=QTY_PLACES, **extra)


class ReorderRule(AuditedModel, OrgOwnedModel):
    """See the module docstring."""

    item = models.ForeignKey(
        "items.Item", on_delete=models.CASCADE, related_name="reorder_rules", verbose_name=_("item")
    )
    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="reorder_rules", verbose_name=_("location")
    )
    reorder_point = _qty(_("reorder point"), default=Decimal(0))
    reorder_qty = _qty(_("reorder quantity"), default=Decimal(0))
    max_level = _qty(_("max level"), null=True, blank=True)
    use_eoq = models.BooleanField(_("use EOQ"), default=False)
    alert_on = models.CharField(
        _("alert on"),
        max_length=10,
        choices=AlertBasis.choices,
        default=AlertBasis.ON_HAND,
        db_default=AlertBasis.ON_HAND,
    )

    class Meta:
        ordering = ("item_id", "location_id")
        verbose_name = _("reorder rule")
        verbose_name_plural = _("reorder rules")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("item", "location"),
                condition=models.Q(deleted_at__isnull=True),
                name="inventory_reorderrule_item_location",
            ),
            models.CheckConstraint(
                condition=models.Q(reorder_point__gte=0) & models.Q(reorder_qty__gte=0),
                name="inventory_reorderrule_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(max_level__isnull=True) | models.Q(max_level__gte=0),
                name="inventory_reorderrule_max_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(max_level__isnull=True)
                | models.Q(max_level__gte=models.F("reorder_point")),
                name="inventory_reorderrule_max_above_point",
            ),
            models.CheckConstraint(
                condition=models.Q(alert_on__in=AlertBasis.values),
                name="inventory_reorderrule_alert_on_valid",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "location"), name="inventory_reorder_loc_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.item_id} @ {self.location_id}: < {self.reorder_point}"

    @property
    def alerts(self) -> bool:
        """A reorder point of zero means no alerts (and no suggestions)."""
        return Decimal(self.reorder_point) > 0

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        item = self.item if self.item_id is not None else None
        if item is not None:
            if item.organisation_id != self.organisation_id:
                errors["item"] = [
                    ValidationError(
                        _("Choose an item of this organisation."), "inventory.reorder.item"
                    )
                ]
            elif not item.is_tracked:
                errors["item"] = [
                    ValidationError(
                        _("%(item)s isn't tracked stock: only tracked items have reorder points.")
                        % {"item": item.code},
                        "inventory.reorder.not_tracked",
                    )
                ]
        location = self.location if self.location_id is not None else None
        if location is not None and location.organisation_id != self.organisation_id:
            errors["location"] = [
                ValidationError(
                    _("Choose a location of this organisation."), "inventory.reorder.location"
                )
            ]
        for name in ("reorder_point", "reorder_qty", "max_level"):
            value = getattr(self, name)
            if value is not None and Decimal(value) < 0:
                errors[name] = [
                    ValidationError(_("Enter zero or more."), "inventory.reorder.negative")
                ]
        if (
            self.max_level is not None
            and "max_level" not in errors
            and Decimal(self.max_level) < Decimal(self.reorder_point or 0)
        ):
            errors["max_level"] = [
                ValidationError(
                    _("The max level can't be below the reorder point (%(point)s).")
                    % {"point": f"{Decimal(self.reorder_point).normalize():f}"},
                    "inventory.reorder.max_below_point",
                )
            ]
        if errors:
            raise InventoryError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
        super().save(*args, **kwargs)


class AlertStatus(models.TextChoices):
    OPEN = "open", _("Open")
    RESOLVED = "resolved", _("Resolved")


class LowStockAlert(OrgOwnedModel):
    """An item × location below its reorder point (H-07-T03; ``numo9.inventory.reorder``).

    Opened by the evaluator when the rule's compared quantity (on hand or available) is below
    the reorder point, with that quantity and the point at the time; **one open alert per item ×
    location** (partial unique index) until it is resolved — stock back at or above the point,
    the point set to zero or the rule removed. ``notified_at``: when the digest named it. Made and
    resolved only by the evaluator (system rows, not audited)."""

    item = models.ForeignKey(
        "items.Item",
        on_delete=models.CASCADE,
        related_name="low_stock_alerts",
        verbose_name=_("item"),
    )
    location = models.ForeignKey(
        Location,
        on_delete=models.PROTECT,
        related_name="low_stock_alerts",
        verbose_name=_("location"),
    )
    rule = models.ForeignKey(
        ReorderRule,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="low_stock_alerts",
        verbose_name=_("reorder rule"),
    )
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=AlertStatus.choices,
        default=AlertStatus.OPEN,
        db_default=AlertStatus.OPEN,
    )
    qty = _qty(_("quantity when opened"), default=Decimal(0))
    reorder_point = _qty(_("reorder point when opened"), default=Decimal(0))
    basis = models.CharField(
        _("alert on"), max_length=10, choices=AlertBasis.choices, default=AlertBasis.ON_HAND
    )
    opened_at = models.DateTimeField(_("opened"), auto_now_add=True)
    resolved_at = models.DateTimeField(_("resolved"), null=True, blank=True)
    notified_at = models.DateTimeField(_("notified"), null=True, blank=True)

    class Meta:
        ordering = ("-opened_at", "-id")
        verbose_name = _("low-stock alert")
        verbose_name_plural = _("low-stock alerts")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("item", "location"),
                condition=models.Q(status="open"),
                name="inventory_lowstock_one_open",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=AlertStatus.values),
                name="inventory_lowstock_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status="open", resolved_at__isnull=True)
                | models.Q(status="resolved", resolved_at__isnull=False),
                name="inventory_lowstock_resolved_in_step",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "status"), name="inventory_lowstock_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.item_id} @ {self.location_id}: {self.qty} < {self.reorder_point}"
