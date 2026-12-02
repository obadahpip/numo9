"""Inventory analytics (H-09): the sales fact snapshot and its freshness.

``SalesItemFact`` (H-09-T03) — one row per **sales document line with an item** as it counts in
the analytics (definitions: ``docs/analytics/metrics.md``): the organisation, the **date** the
figures count on, the ``kind`` of row (``invoice`` — a line of the current invoice revision;
``void`` — the same figures negated on the void date; ``credit_note`` — a credit-note line,
negative; ``cost_adjustment`` — a cost correction of a sales movement, COGS only), the item, the
location the stock left from (tracked items; empty otherwise), the customer, the item's category,
the customer's price list and the item type at build time, then ``qty_base`` (the item's base
unit), ``revenue_base`` and ``cogs_base`` (organisation base currency, two decimals) and the
document references (``document_type`` ``sales.invoice`` / ``sales.credit_note``, the document,
revision and line public ids and the number shown).

The rows are **derived data**: written only by ``numo9.inventory.analytics_facts`` (rebuilt per
document on post / revise / void, and in full nightly and on demand), never edited by people.
Like the journal lines (ADR-0003 §5) the table is **hash-partitioned by organisation** (16
partitions, ``numo9.inventory.analytics_partitions``): primary key ``(organisation, id)``, ``id``
from the sequence ``inventory_salesitemfact_id_seq``; every query is per organisation (scoped
manager + forced RLS), so it reads one partition. No public id, creator or soft delete.

``SalesFactState`` (H-09-T05) — one row per organisation: the last full rebuild (``built_at``,
the "as of" stamp), the last incremental update (``updated_at``), rows and duration.

``AnalyticsSettings`` (H-09-T07) — the organisation's ABC thresholds: class A up to ``abc_a`` %
of revenue (80 by default), class B the next ``abc_b`` % (15), C the rest (5). One row per
organisation, made on the first change (the defaults apply until then); audited.
"""

from __future__ import annotations

from decimal import Decimal
from typing import ClassVar

from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

from .models import QTY_DIGITS, QTY_PLACES, Location

MONEY_DIGITS = 18
MONEY_PLACES = 2


class FactKind(models.TextChoices):
    INVOICE = "invoice", _("Invoice")
    VOID = "void", _("Void")
    CREDIT_NOTE = "credit_note", _("Credit note")
    COST_ADJUSTMENT = "cost_adjustment", _("Cost correction")


class FactDocument(models.TextChoices):
    INVOICE = "sales.invoice", _("Invoice")
    CREDIT_NOTE = "sales.credit_note", _("Credit note")


class SalesItemFact(OrgOwnedModel):
    """One sales line with an item as the analytics count it (module docstring)."""

    pk = models.CompositePrimaryKey("organisation", "id")
    id = models.BigIntegerField(
        _("fact ID"),
        editable=False,
        db_default=models.Func(models.Value("inventory_salesitemfact_id_seq"), function="nextval"),
    )
    date = models.DateField(_("date"))
    kind = models.CharField(_("kind"), max_length=16, choices=FactKind.choices)
    item = models.ForeignKey(
        "items.Item", on_delete=models.PROTECT, related_name="+", verbose_name=_("item")
    )
    location = models.ForeignKey(
        Location,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        db_index=False,
        verbose_name=_("location"),
    )
    customer = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
        verbose_name=_("customer"),
    )
    category = models.ForeignKey(
        "items.ItemCategory",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        db_index=False,
        verbose_name=_("category"),
    )
    price_list = models.ForeignKey(
        "items.PriceList",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        db_index=False,
        verbose_name=_("price list"),
    )
    item_type = models.CharField(_("item type"), max_length=12)
    qty_base = models.DecimalField(
        _("quantity (base unit)"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES
    )
    revenue_base = models.DecimalField(
        _("net revenue (base currency)"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )
    cogs_base = models.DecimalField(
        _("cost of goods sold (base currency)"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
    )
    document_type = models.CharField(
        _("document type"), max_length=20, choices=FactDocument.choices
    )
    document_id = models.UUIDField(_("document"))
    revision_id = models.UUIDField(_("revision"), null=True, blank=True)
    line_id = models.UUIDField(_("document line"))
    document_number = models.CharField(_("number"), max_length=50, blank=True)

    public_id = None  # type: ignore[assignment]
    created_by = None
    deleted_at = None

    class Meta:
        ordering = ("date", "id")
        verbose_name = _("sales item fact")
        verbose_name_plural = _("sales item facts")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=FactKind.values),
                name="inventory_salesfact_kind_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(document_type__in=FactDocument.values),
                name="inventory_salesfact_document_valid",
            ),
            # A cost correction moves COGS only.
            models.CheckConstraint(
                condition=~models.Q(kind=FactKind.COST_ADJUSTMENT)
                | models.Q(qty_base=0, revenue_base=0),
                name="inventory_salesfact_adjustment_cogs_only",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # The rankings: one organisation, a date range, grouped by item (index-only scan).
            models.Index(
                fields=("organisation", "date", "item"),
                include=("qty_base", "revenue_base", "cogs_base"),
                name="inventory_salesfact_rank_idx",
            ),
            # The item's Analytics tab and the drill-down to lines.
            models.Index(
                fields=("organisation", "item", "date"), name="inventory_salesfact_item_idx"
            ),
            # Incremental rebuild of one document.
            models.Index(
                fields=("organisation", "document_type", "document_id"),
                name="inventory_salesfact_doc_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.date.isoformat()} {self.kind} {self.item_id} {self.revenue_base}"


class SalesFactState(OrgOwnedModel):
    """When an organisation's facts were last built (H-09-T05): ``built_at`` — the last full
    rebuild (nightly job or Refresh), the **"as of"** stamp every analytics figure shows;
    ``updated_at`` — the last incremental update by a document; ``rows`` and ``duration_ms`` of
    the last full rebuild. One row per organisation, written by
    ``numo9.inventory.analytics_facts.rebuild``."""

    built_at = models.DateTimeField(_("built at"))
    rows = models.PositiveIntegerField(_("rows"), default=0)
    duration_ms = models.PositiveIntegerField(_("duration (ms)"), default=0)

    created_by = None
    deleted_at = None

    class Meta:
        verbose_name = _("sales fact state")
        verbose_name_plural = _("sales fact states")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("organisation",), name="inventory_salesfactstate_once"),
        ]

    def __str__(self) -> str:
        return f"{self.organisation_id}: {self.built_at.isoformat()}"


#: Default ABC thresholds (% of revenue): A 80, B 15, C the rest (5).
ABC_A_DEFAULT = Decimal("80")
ABC_B_DEFAULT = Decimal("15")


class AnalyticsSettings(AuditedModel, OrgOwnedModel):
    """The organisation's ABC thresholds (H-09-T07; module docstring)."""

    abc_a = models.DecimalField(
        _("class A: share of revenue (%)"),
        max_digits=5,
        decimal_places=2,
        default=ABC_A_DEFAULT,
        db_default=ABC_A_DEFAULT,
    )
    abc_b = models.DecimalField(
        _("class B: next share of revenue (%)"),
        max_digits=5,
        decimal_places=2,
        default=ABC_B_DEFAULT,
        db_default=ABC_B_DEFAULT,
    )

    class Meta:
        verbose_name = _("analytics settings")
        verbose_name_plural = _("analytics settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(deleted_at__isnull=True),
                name="inventory_analyticssettings_one_per_org",
            ),
            # A > 0, B ≥ 0 and something left for C.
            models.CheckConstraint(
                condition=models.Q(abc_a__gt=0, abc_b__gte=0)
                & models.Q(abc_a__lt=Decimal(100) - models.F("abc_b")),
                name="inventory_analyticssettings_abc_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"ABC {self.abc_a} / {self.abc_b}"

    @property
    def abc_c(self) -> Decimal:
        return Decimal(100) - Decimal(self.abc_a) - Decimal(self.abc_b)

    def audit_label(self) -> str:
        return str(_("Analytics settings"))
