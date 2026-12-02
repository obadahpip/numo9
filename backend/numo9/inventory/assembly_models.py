"""Simple assemblies (H-08): bills of materials.

``BillOfMaterials`` (H-08-T02) — how one **assembled item** (tracked stock) is built from
components: a **version** number (1, 2… per item, unique), the date it is **effective from**
and a **status** — draft (editable), active (in force from its date until the next active
version's) or archived. The version in force on a date is the active one with the latest
effective date on or before it (``numo9.inventory.assemblies.bom_in_force``); two active versions
of an item never share a date (partial unique index). An active version is never edited: a change
is a new version, so builds keep the bill they were made with (versioning keeps history). The
optional ``labour_cost`` (per assembled unit) and ``absorption_account`` are the defaults a build
takes for its labour / overhead line.

``BomLine`` (H-08-T02) — one component of a version: the item, the **quantity per assembled
unit in the component's base unit** (H-02; > 0, six decimals like stock quantities) and an
optional **scrap %** (0 ≤ scrap < 100) — the build consumes ``qty × (1 + scrap %)`` per unit.
A component appears once per version (unique). Single level: a component may itself be an
assembly built separately, but no chain of bills may lead back to the assembly
(``numo9.inventory.assemblies.check_cycles``, H-08-T03).

``AssemblyBuild`` (H-08-T05) — a stock document (number ``BLD-0001`` given when posted, date,
status draft / posted / reversed like adjustments and transfers): build ``quantity`` units of the
assembled item at a location from the bill version in force (``bom``), with an optional labour /
overhead amount (``labour_amount``, for the whole build) credited to ``absorption_account`` and,
for a batch- or serial-tracked assembly, the batches / serial numbers of the units made
(``tracking``). Posting (``numo9.inventory.assembly_builds.post_build``) fills the costs: the
components' total, the total (components + labour) and the unit cost of the finished goods, and
links the journals (``journal_entry``: finished-goods inventory against component inventory when
their accounts differ; ``labour_entry``: the labour / overhead absorption).

``AssemblyBuildLine`` — one component of a build, copied from the bill when the draft is made
(quantity per unit and scrap % as they were: the bill may change later), the **needed quantity**
(``numo9.inventory.assembly_rollup.needed``: rounded up), the batches / serial numbers to issue
and, once posted, the unit and total cost the issue took.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

from .models import COST_DIGITS, COST_PLACES, QTY_DIGITS, QTY_PLACES, Location, StockDocument

#: Scrap percentages: 0 ≤ scrap < 100, two decimals.
SCRAP_DIGITS = 5
SCRAP_PLACES = 2


class BomStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    ACTIVE = "active", _("Active")
    ARCHIVED = "archived", _("Archived")


class BillOfMaterials(AuditedModel, OrgOwnedModel):
    """A version of an assembled item's bill of materials (module docstring)."""

    item = models.ForeignKey(
        "items.Item",
        on_delete=models.PROTECT,
        related_name="boms",
        verbose_name=_("assembled item"),
    )
    version = models.PositiveIntegerField(_("version"))
    effective_from = models.DateField(_("effective from"))
    status = models.CharField(
        _("status"), max_length=10, choices=BomStatus.choices, default=BomStatus.DRAFT
    )
    notes = models.TextField(_("notes"), blank=True)
    #: Defaults of a build's labour / overhead line: an amount per assembled unit and the
    #: account it is credited to (absorbed); none when zero.
    labour_cost = models.DecimalField(
        _("labour / overhead per unit"),
        max_digits=COST_DIGITS,
        decimal_places=COST_PLACES,
        default=Decimal(0),
        db_default=Decimal(0),
    )
    absorption_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("labour / overhead absorption account"),
    )

    class Meta:
        ordering = ("item_id", "-version")
        verbose_name = _("bill of materials")
        verbose_name_plural = _("bills of materials")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation", "item", "version", name="inventory_bom_version_unique"
            ),
            models.UniqueConstraint(
                "organisation",
                "item",
                "effective_from",
                condition=models.Q(status="active"),
                name="inventory_bom_active_date_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1), name="inventory_bom_version_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=BomStatus.values), name="inventory_bom_status_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(labour_cost__gte=0),
                name="inventory_bom_labour_not_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item.code} v{self.version}" if self.item_id else f"v{self.version}"

    def audit_label(self) -> str:
        return str(self)

    @property
    def is_draft(self) -> bool:
        return self.status == BomStatus.DRAFT

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self.version and self.item_id is not None:
            self.version = next_version(self.organisation_id, self.item_id)
        super().save(*args, **kwargs)


def next_version(organisation_id: Any, item_id: Any) -> int:
    """The item's next version number (1 for its first bill; deleted ones keep theirs)."""
    top = (
        BillOfMaterials._base_manager.filter(organisation_id=organisation_id, item_id=item_id)
        .order_by("-version")
        .values_list("version", flat=True)
        .first()
    )
    return int(top or 0) + 1


class BomLine(OrgOwnedModel):
    """A component of a bill of materials (module docstring)."""

    bom = models.ForeignKey(
        BillOfMaterials,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name=_("bill of materials"),
    )
    position = models.PositiveIntegerField(_("position"), default=0)
    component = models.ForeignKey(
        "items.Item",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("component"),
    )
    qty = models.DecimalField(
        _("quantity per unit (component base unit)"),
        max_digits=QTY_DIGITS,
        decimal_places=QTY_PLACES,
    )
    scrap_pct = models.DecimalField(
        _("scrap %"),
        max_digits=SCRAP_DIGITS,
        decimal_places=SCRAP_PLACES,
        default=Decimal(0),
        db_default=Decimal(0),
    )
    notes = models.CharField(_("notes"), max_length=200, blank=True)

    class Meta:
        ordering = ("position", "id")
        verbose_name = _("bill of materials line")
        verbose_name_plural = _("bill of materials lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint("bom", "component", name="inventory_bomline_component_unique"),
            models.CheckConstraint(
                condition=models.Q(qty__gt=0), name="inventory_bomline_qty_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(scrap_pct__gte=0, scrap_pct__lt=100),
                name="inventory_bomline_scrap_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.component_id} × {self.qty}"

    @property
    def gross_qty(self) -> Decimal:
        """Quantity consumed per assembled unit, scrap included: qty × (1 + scrap %)."""
        return Decimal(self.qty) * (1 + Decimal(self.scrap_pct) / 100)


class AssemblyBuild(StockDocument):
    """A build of assembled items (module docstring)."""

    bom = models.ForeignKey(
        BillOfMaterials,
        on_delete=models.PROTECT,
        related_name="builds",
        verbose_name=_("bill of materials"),
    )
    item = models.ForeignKey(
        "items.Item", on_delete=models.PROTECT, related_name="+", verbose_name=_("assembled item")
    )
    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="+", verbose_name=_("location")
    )
    quantity = models.DecimalField(
        _("quantity (base unit)"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES
    )
    labour_amount = models.DecimalField(
        _("labour / overhead"),
        max_digits=18,
        decimal_places=2,
        default=Decimal(0),
        db_default=Decimal(0),
    )
    absorption_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("labour / overhead absorption account"),
    )
    #: The batches / serial numbers of the units made (batch- or serial-tracked assembly).
    tracking = models.JSONField(
        _("batches and serial numbers"),
        default=dict,
        blank=True,
        db_default=models.Value({}, models.JSONField()),
    )
    components_cost = models.DecimalField(
        _("components cost"),
        max_digits=18,
        decimal_places=2,
        default=Decimal(0),
        db_default=Decimal(0),
    )
    total_cost = models.DecimalField(
        _("total cost"),
        max_digits=18,
        decimal_places=2,
        default=Decimal(0),
        db_default=Decimal(0),
    )
    unit_cost = models.DecimalField(
        _("unit cost"),
        max_digits=COST_DIGITS,
        decimal_places=COST_PLACES,
        default=Decimal(0),
        db_default=Decimal(0),
    )
    journal_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal"),
    )
    labour_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("labour / overhead journal"),
    )

    class Meta:
        ordering = ("-date", "-id")
        verbose_name = _("assembly build")
        verbose_name_plural = _("assembly builds")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            *StockDocument.document_constraints("inventory_build"),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="inventory_build_quantity_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(labour_amount__gte=0),
                name="inventory_build_labour_not_negative",
            ),
        ]


class AssemblyBuildLine(OrgOwnedModel):
    """A component of a build (module docstring)."""

    build = models.ForeignKey(
        AssemblyBuild, on_delete=models.CASCADE, related_name="lines", verbose_name=_("build")
    )
    position = models.PositiveIntegerField(_("position"), default=0)
    component = models.ForeignKey(
        "items.Item", on_delete=models.PROTECT, related_name="+", verbose_name=_("component")
    )
    qty_per_unit = models.DecimalField(
        _("quantity per unit (component base unit)"),
        max_digits=QTY_DIGITS,
        decimal_places=QTY_PLACES,
    )
    scrap_pct = models.DecimalField(
        _("scrap %"),
        max_digits=SCRAP_DIGITS,
        decimal_places=SCRAP_PLACES,
        default=Decimal(0),
        db_default=Decimal(0),
    )
    needed_qty = models.DecimalField(
        _("needed quantity"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES
    )
    tracking = models.JSONField(
        _("batches and serial numbers"),
        default=dict,
        blank=True,
        db_default=models.Value({}, models.JSONField()),
    )
    unit_cost = models.DecimalField(
        _("unit cost"),
        max_digits=COST_DIGITS,
        decimal_places=COST_PLACES,
        default=Decimal(0),
        db_default=Decimal(0),
    )
    total_cost = models.DecimalField(
        _("total cost"),
        max_digits=18,
        decimal_places=2,
        default=Decimal(0),
        db_default=Decimal(0),
    )

    class Meta:
        ordering = ("position", "id")
        verbose_name = _("assembly build line")
        verbose_name_plural = _("assembly build lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "build", "component", name="inventory_buildline_component_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(needed_qty__gt=0), name="inventory_buildline_needed_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.component_id} × {self.needed_qty}"
