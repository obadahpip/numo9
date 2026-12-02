"""Stock takes (H-07-T09), imported at the end of ``numo9.inventory.models``.

``StockTake`` — a count of one location: draft → **counting** (started: the **snapshot** of the
system quantity of every item there is taken; nothing is frozen, movements continue) →
**submitted** (the count is finished; expected and variance are computed) → **approved** (the
variances post as one stock adjustment with reason "count", ``adjustment``) — or cancelled before
approval. ``blind``: counters don't see the snapshot until the count is submitted. Numbered
``ST-0001`` when started. Who started, submitted and approved it, and when. Audited.

``StockTakeLine`` — one item (or one batch / one serial number of a batch- or serial-tracked
item) of the count: ``snapshot_qty`` (system quantity at the start), ``counted_qty`` (empty until
counted; who counted it and when), and, from submission, ``moved_qty`` (movements of the line
since the start), ``expected_qty`` (= snapshot + moved) and ``variance`` (= counted − expected).
One line per stock take × item × batch × serial (empty batch / serial included). Quantities in the
item's base unit.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

from .models import QTY_DIGITS, QTY_PLACES, Location


class StockTakeStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    COUNTING = "counting", _("Counting")
    SUBMITTED = "submitted", _("Submitted")
    APPROVED = "approved", _("Approved")
    CANCELLED = "cancelled", _("Cancelled")


def _person(name: Any) -> models.ForeignKey[Any, Any]:
    return models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=name,
    )


def _qty(name: Any, **extra: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(name, max_digits=QTY_DIGITS, decimal_places=QTY_PLACES, **extra)


class StockTake(AuditedModel, OrgOwnedModel):
    """See the module docstring."""

    number = models.CharField(_("number"), max_length=20, blank=True, default="")
    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="stock_takes", verbose_name=_("location")
    )
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=StockTakeStatus.choices,
        default=StockTakeStatus.DRAFT,
        db_default=StockTakeStatus.DRAFT,
    )
    blind = models.BooleanField(_("blind count"), default=True)
    notes = models.TextField(_("notes"), blank=True)
    started_at = models.DateTimeField(_("started"), null=True, blank=True)
    started_by = _person(_("started by"))
    submitted_at = models.DateTimeField(_("submitted"), null=True, blank=True)
    submitted_by = _person(_("submitted by"))
    approved_at = models.DateTimeField(_("approved"), null=True, blank=True)
    approved_by = _person(_("approved by"))
    cancelled_at = models.DateTimeField(_("cancelled"), null=True, blank=True)
    adjustment = models.OneToOneField(
        "inventory.StockAdjustment",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stock_take",
        verbose_name=_("count adjustment"),
    )
    version = models.PositiveIntegerField(_("version"), default=1)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("stock take")
        verbose_name_plural = _("stock takes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "number"),
                condition=~models.Q(number=""),
                name="inventory_stocktake_number_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=StockTakeStatus.values),
                name="inventory_stocktake_status_valid",
            ),
            # Started (counting or later) ⇔ snapshot taken: it has its number and start time.
            models.CheckConstraint(
                condition=models.Q(status__in=("draft", "cancelled"))
                | (~models.Q(number="") & models.Q(started_at__isnull=False)),
                name="inventory_stocktake_started_numbered",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="approved") | models.Q(approved_at__isnull=False),
                name="inventory_stocktake_approved_dated",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "status"), name="inventory_stocktake_status_idx"),
        ]

    def __str__(self) -> str:
        return self.number or str(_("Draft stock take"))

    @property
    def is_open(self) -> bool:
        return self.status in (StockTakeStatus.DRAFT, StockTakeStatus.COUNTING)


class StockTakeLine(OrgOwnedModel):
    """See the module docstring."""

    stock_take = models.ForeignKey(
        StockTake, on_delete=models.CASCADE, related_name="lines", verbose_name=_("stock take")
    )
    position = models.PositiveIntegerField(_("position"), default=0)
    item = models.ForeignKey(
        "items.Item", on_delete=models.PROTECT, related_name="+", verbose_name=_("item")
    )
    batch = models.ForeignKey(
        "inventory.Batch",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("batch"),
    )
    serial = models.ForeignKey(
        "inventory.SerialNumber",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("serial number"),
    )
    snapshot_qty = _qty(_("system quantity at the start"), default=Decimal(0))
    counted_qty = _qty(_("counted quantity"), null=True, blank=True)
    counted_by = _person(_("counted by"))
    counted_at = models.DateTimeField(_("counted"), null=True, blank=True)
    moved_qty = _qty(_("moved since the start"), null=True, blank=True)
    expected_qty = _qty(_("expected quantity"), null=True, blank=True)
    variance = _qty(_("variance"), null=True, blank=True)

    class Meta:
        ordering = ("position", "id")
        verbose_name = _("stock take line")
        verbose_name_plural = _("stock take lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("stock_take", "item", "batch", "serial"),
                nulls_distinct=False,
                name="inventory_stocktakeline_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(counted_qty__isnull=True) | models.Q(counted_qty__gte=0),
                name="inventory_stocktakeline_counted_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(batch__isnull=True) | models.Q(serial__isnull=True),
                name="inventory_stocktakeline_batch_or_serial",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.stock_take_id}: {self.item_id} {self.counted_qty}"
