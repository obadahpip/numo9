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
organisation, made on the first change (the defaults apply until then); audited. H-10-T05 adds the
movement classes' thresholds — ``dead_days`` (no sale for 180 days while stock is on hand),
``slow_cover_days`` (cover above 180 days), ``fast_cover_days`` (cover at most 30 days while
selling) — the movement analysis' default ``window`` (90 days) and whether it excludes stock-out
days by default (``exclude_stockouts``, off). H-12-T07 adds ``min_margin_pct``: the price guard
rail warns when a scenario line's projected contribution margin % is below it (0 by default).

``StockDailySnapshot`` (H-10-T02) — the **closing on hand of a day** per item and location: the
quantity (base unit) and value (base currency) of the stock movements dated on or before that
date — exactly the as-of on hand (``numo9.inventory.asof``) and the valuation report's figures.
Sparse: a pair with zero quantity and zero value has no row that day (absent = 0). Derived data,
written only by ``numo9.inventory.snapshots`` (nightly, on demand for an analysis window, and the
``backfill_stock_snapshots`` command); primary key ``(organisation, date, item, location)``, no
public id, creator, timestamps or soft delete (storage: one row per stocked pair per day). The
table is **range-partitioned by month** on ``date`` (``numo9.inventory.snapshot_partitions``,
ADR-0005 §1 layout of the audit events) with a default partition; retention is **daily for three
years, month-end rows beyond** (``snapshots.compact``).

``SnapshotState`` (H-10-T02) — one row per organisation: the snapshots are complete from
``first_date`` through ``last_date``; ``dirty_from`` is the earliest date a stock movement posted
since the last build changed (set in the movement's transaction), rebuilt at the next build.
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
#: Default movement-class thresholds (H-10-T05), in days.
DEAD_DAYS_DEFAULT = 180
SLOW_COVER_DEFAULT = 180
FAST_COVER_DEFAULT = 30
WINDOW_DEFAULT = 90
MOVEMENT_WINDOWS = (30, 90, 180, 365)
#: Price guard rail (H-12-T07): warn below this contribution margin % (0 = below break-even).
MIN_MARGIN_DEFAULT = Decimal("0")
#: Longest threshold accepted (ten years).
THRESHOLD_MAX_DAYS = 3650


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
    dead_days = models.PositiveIntegerField(
        _("dead: days without a sale"), default=DEAD_DAYS_DEFAULT, db_default=DEAD_DAYS_DEFAULT
    )
    slow_cover_days = models.PositiveIntegerField(
        _("slow: cover above (days)"), default=SLOW_COVER_DEFAULT, db_default=SLOW_COVER_DEFAULT
    )
    fast_cover_days = models.PositiveIntegerField(
        _("fast: cover at most (days)"), default=FAST_COVER_DEFAULT, db_default=FAST_COVER_DEFAULT
    )
    window = models.PositiveSmallIntegerField(
        _("default analysis window (days)"), default=WINDOW_DEFAULT, db_default=WINDOW_DEFAULT
    )
    exclude_stockouts = models.BooleanField(
        _("exclude stock-out days by default"), default=False, db_default=False
    )
    min_margin_pct = models.DecimalField(
        _("minimum contribution margin for prices (%)"),
        max_digits=5,
        decimal_places=2,
        default=MIN_MARGIN_DEFAULT,
        db_default=MIN_MARGIN_DEFAULT,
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
            # H-10-T05: 1 … 3650 days, Fast below Slow, a window the analysis offers.
            models.CheckConstraint(
                condition=models.Q(
                    dead_days__gte=1,
                    dead_days__lte=THRESHOLD_MAX_DAYS,
                    fast_cover_days__gte=1,
                    slow_cover_days__lte=THRESHOLD_MAX_DAYS,
                    fast_cover_days__lt=models.F("slow_cover_days"),
                    window__in=MOVEMENT_WINDOWS,
                ),
                name="inventory_analyticssettings_movement_valid",
            ),
            # H-12-T07: a minimum margin below 100 % (a negative one tolerates losses).
            models.CheckConstraint(
                condition=models.Q(min_margin_pct__gt=-100, min_margin_pct__lt=100),
                name="inventory_analyticssettings_min_margin_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"ABC {self.abc_a} / {self.abc_b}"

    @property
    def abc_c(self) -> Decimal:
        return Decimal(100) - Decimal(self.abc_a) - Decimal(self.abc_b)

    def audit_label(self) -> str:
        return str(_("Analytics settings"))


class StockDailySnapshot(OrgOwnedModel):
    """Closing on hand of one item at one location on one day (module docstring)."""

    pk = models.CompositePrimaryKey("organisation", "date", "item", "location")
    # The primary key starts with the organisation: no index of its own (storage).
    organisation = models.ForeignKey(
        "tenancy.Organisation",
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
        verbose_name=_("organisation"),
    )
    date = models.DateField(_("date"))
    item = models.ForeignKey(
        "items.Item",
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
        verbose_name=_("item"),
    )
    location = models.ForeignKey(
        Location,
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
        verbose_name=_("location"),
    )
    qty = models.DecimalField(
        _("quantity on hand (base unit)"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES
    )
    value = models.DecimalField(
        _("value (base currency)"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )

    public_id = None  # type: ignore[assignment]
    created_by = None
    created_at = None  # type: ignore[assignment]
    updated_at = None  # type: ignore[assignment]
    deleted_at = None

    class Meta:
        ordering = ("date", "item", "location")
        verbose_name = _("stock daily snapshot")
        verbose_name_plural = _("stock daily snapshots")

    def __str__(self) -> str:
        return f"{self.date.isoformat()} {self.item_id}@{self.location_id} {self.qty}"


class SnapshotState(OrgOwnedModel):
    """How far an organisation's daily snapshots reach (module docstring)."""

    first_date = models.DateField(_("complete from"))
    last_date = models.DateField(_("complete through"))
    dirty_from = models.DateField(_("changed from"), null=True, blank=True)
    built_at = models.DateTimeField(_("built at"))
    rows = models.PositiveIntegerField(_("rows written by the last build"), default=0)
    duration_ms = models.PositiveIntegerField(_("duration (ms)"), default=0)

    created_by = None
    deleted_at = None

    class Meta:
        verbose_name = _("stock snapshot state")
        verbose_name_plural = _("stock snapshot states")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("organisation",), name="inventory_snapshotstate_once"),
            models.CheckConstraint(
                condition=models.Q(first_date__lte=models.F("last_date")),
                name="inventory_snapshotstate_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.organisation_id}: {self.first_date} … {self.last_date}"
