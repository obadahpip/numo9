"""Stock locations and levels (H-03).

``Location`` (H-03-T02) — where an organisation keeps stock: a tree of at most
``LOCATION_MAX_DEPTH`` levels (warehouse → zone → bin). Each location has a ``code`` (unique in
the organisation with case ignored, archived ones included: movements keep naming them), a
``name``, an optional address and a status (active / archived, ``archived_at`` kept in step —
database check). **Exactly one live location is the default** (``is_default``, partial unique
index on the organisation): new documents start there. The first one, "Main", is created when the
organisation is first entitled to Inventory (``numo9.inventory.locations``). A location can't be
inside itself, inside another organisation's location or inside an archived one.

``StockLevel`` (H-03-T03) — the cached quantities of one item at one location: on hand, reserved
(confirmed sales orders / quotes when reservation is on) and on order (approved purchase orders
not yet received), in the item's **base unit** (H-02). One row per item × location (unique). On
hand is never typed: it is the sum of the item's stock movements there (H-04) and is changed only
by ``numo9.inventory.stock.StockLevelService`` in the movement's transaction, under a row lock.
Quantities are ``Decimal(QTY_DIGITS, QTY_PLACES)``: six decimals cover an item's quantity
precision (up to 4 on document lines) after a unit conversion (factors have 6 decimals).

``StockMovement`` (H-04-T02) — one change of stock: an item at a location on a date, of a type
(receipt, issue, adjustment, transfer out / in, assembly issue / receipt), with a **signed** base
quantity (+ in, − out), its unit cost and total cost (same sign as the quantity), the source it
came from (``source_type`` / ``source_id`` / ``source_line_id``: a goods receipt, a bill, an
invoice revision, a credit note, an adjustment, a transfer…), the journal it posted
(``journal_entry``; none for a transfer between locations of one inventory account), the movement
it reverses (``reversal_of``: one reversal per movement) and nullable batch / serial references
(H-06). Movements are **append-only**: a ``django-pgtrigger`` trigger refuses every UPDATE and
DELETE at the database, so a correction is always a new, opposite movement.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

import pgtrigger
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

#: Deepest level of the location tree: warehouse (1) → zone (2) → bin (3).
LOCATION_MAX_DEPTH = 3
#: Stock quantities: Decimal(24, 6) in the item's base unit (H-03-T03; H-04 movements reuse it).
QTY_DIGITS = 24
QTY_PLACES = 6
#: What a location code may hold: a letter or digit, then letters, digits, ".", "_" or "-".
LOCATION_CODE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$"


class InventoryError(ValidationError):
    """A refused stock change: ``{field: [error]}`` or a single message, each with a stable code
    (``inventory.…``). ``status_code`` is the HTTP status the API answers with."""

    status_code = 400

    @classmethod
    def on(cls, field: str, message: Any, code: str) -> InventoryError:
        return cls({field: ValidationError(message, code=code)})

    def as_response(self) -> Any:
        """The API answer: ``{"code", "detail"}`` (plus ``field`` for a field error) with
        ``status_code`` — the shape of the other 409 answers (e.g. the item type lock)."""
        from rest_framework.response import Response

        if hasattr(self, "error_dict"):
            field, errors = next(iter(self.error_dict.items()))
            first = errors[0]
            body = {"code": first.code, "detail": str(first.messages[0]), "field": field}
        else:
            first = self.error_list[0]
            body = {"code": first.code, "detail": str(first.messages[0])}
        return Response(body, status=self.status_code)


class LocationHasStock(InventoryError):
    """Archiving a location that still holds stock (H-03-T07)."""

    status_code = 409


class DefaultLocationNeeded(InventoryError):
    """Archiving the default location without naming the new default (H-03-T07)."""

    status_code = 409


class LocationStatus(models.TextChoices):
    ACTIVE = "active", _("Active")
    ARCHIVED = "archived", _("Archived")


class Location(AuditedModel, OrgOwnedModel):
    """A place where stock is kept (H-03-T02); see the module docstring.

    - ``parent`` — the location it is inside (empty for a warehouse or store);
    - ``code`` / ``name`` — short code (``MAIN-A-01``) and display name ("Bin A-01");
    - ``address_*`` — optional street address (a warehouse's, usually);
    - ``is_default`` — the one default location of the organisation (always active);
    - ``status`` / ``archived_at`` — archived locations are hidden from pickers and hold no stock
      (H-03-T07);
    - ``depth`` — 1 for a top-level location, derived from ``parent``.
    """

    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
        verbose_name=_("inside location"),
    )
    code = models.CharField(_("code"), max_length=32)
    name = models.CharField(_("name"), max_length=120)
    address_line1 = models.CharField(_("street address"), max_length=200, blank=True)
    address_line2 = models.CharField(_("address line 2"), max_length=200, blank=True)
    city = models.CharField(_("city"), max_length=100, blank=True)
    province = models.CharField(
        _("province or territory"),
        max_length=50,
        blank=True,
        help_text=_("Two-letter code (ON, QC…) for a Canadian address."),
    )
    postal_code = models.CharField(_("postal code"), max_length=16, blank=True)
    country = models.CharField(
        _("country"),
        max_length=2,
        default="CA",
        help_text=_("ISO 3166-1 two-letter code; CA for Canada."),
    )
    is_default = models.BooleanField(_("default location"), default=False)
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=LocationStatus.choices,
        default=LocationStatus.ACTIVE,
        db_default=LocationStatus.ACTIVE,
    )
    archived_at = models.DateTimeField(_("archived"), null=True, blank=True)
    depth = models.PositiveSmallIntegerField(_("depth"), default=1, editable=False)

    #: Derived from ``parent`` and ``status``: those changes are the history lines.
    audit_exclude: ClassVar[frozenset[str]] = frozenset({"depth", "archived_at"})

    class Meta:
        ordering = ("depth", "code")
        verbose_name = _("location")
        verbose_name_plural = _("locations")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("code"),
                condition=models.Q(deleted_at__isnull=True),
                name="inventory_location_code_unique",
            ),
            # Exactly one default per organisation: at most one here, at least one kept by the
            # seed, ``make_default`` and the archive guard (H-03-T07).
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(is_default=True, deleted_at__isnull=True),
                name="inventory_location_one_default",
            ),
            models.CheckConstraint(
                condition=models.Q(code__regex=LOCATION_CODE_PATTERN),
                name="inventory_location_code_format",
            ),
            models.CheckConstraint(
                condition=~models.Q(name=""), name="inventory_location_name_not_blank"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=LocationStatus.values),
                name="inventory_location_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status=LocationStatus.ACTIVE, archived_at__isnull=True)
                | models.Q(status=LocationStatus.ARCHIVED, archived_at__isnull=False),
                name="inventory_location_status_archived_at",
            ),
            models.CheckConstraint(
                condition=models.Q(is_default=False) | models.Q(status=LocationStatus.ACTIVE),
                name="inventory_location_default_active",
            ),
            models.CheckConstraint(
                condition=models.Q(depth__gte=1, depth__lte=LOCATION_MAX_DEPTH),
                name="inventory_location_max_depth",
            ),
            models.CheckConstraint(
                condition=~models.Q(parent=models.F("pk")), name="inventory_location_not_own_parent"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "parent"), name="inventory_location_parent_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"

    def audit_label(self) -> str:
        return str(self)

    def audit_action(self, verb: str) -> str:
        """Archiving, reactivating and becoming the default read as their own actions in the
        audit log (H-03-T14)."""
        return super().audit_action(getattr(self, "_audit_verb", None) or verb)

    def _audit_write(
        self, adding: bool, before: dict[str, Any] | None, after: dict[str, Any]
    ) -> None:
        verb = None
        if not adding and before is not None:
            if before.get("status") != after.get("status"):
                verb = (
                    "archived" if after.get("status") == LocationStatus.ARCHIVED else "reactivated"
                )
            elif not before.get("is_default") and after.get("is_default"):
                verb = "made_default"
        self._audit_verb = verb
        try:
            super()._audit_write(adding, before, after)
        finally:
            self._audit_verb = None

    @property
    def is_archived(self) -> bool:
        return self.status == LocationStatus.ARCHIVED

    # ---- tree --------------------------------------------------------------------------------

    def ancestors(self) -> list[Location]:
        """The locations this one is inside, nearest first."""
        chain: list[Location] = []
        node = self.parent if self.parent_id is not None else None
        while node is not None and len(chain) <= LOCATION_MAX_DEPTH:
            chain.append(node)
            node = node.parent if node.parent_id is not None else None
        return chain

    def descendant_ids(self) -> list[int]:
        """Primary keys of the live locations inside this one, at any level."""
        found: list[int] = []
        frontier = [self.pk]
        while frontier:
            frontier = list(
                Location._base_manager.filter(
                    organisation_id=self.organisation_id,
                    parent_id__in=frontier,
                    deleted_at__isnull=True,
                ).values_list("pk", flat=True)
            )
            found.extend(frontier)
        return found

    def subtree_height(self) -> int:
        """Levels in this location's subtree: 1 without children, 2 with children only…"""
        height, frontier = 1, [self.pk]
        while True:
            frontier = list(
                Location._base_manager.filter(
                    parent_id__in=frontier, deleted_at__isnull=True
                ).values_list("pk", flat=True)
            )
            if not frontier:
                return height
            height += 1

    def path_label(self) -> str:
        """ "Main Warehouse › Zone A › Bin A-01"."""
        return " › ".join([*(a.name for a in reversed(self.ancestors())), self.name])

    # ---- validation and save -----------------------------------------------------------------

    def normalise(self) -> None:
        self.code = (self.code or "").strip()
        self.name = " ".join((self.name or "").split())
        self.province = (self.province or "").strip().upper()
        self.country = (self.country or "CA").strip().upper()
        self.postal_code = " ".join((self.postal_code or "").upper().split())
        if self.status == LocationStatus.ARCHIVED and self.archived_at is None:
            self.archived_at = timezone.now()
        elif self.status == LocationStatus.ACTIVE:
            self.archived_at = None
        parent = self.parent if self.parent_id is not None else None
        self.depth = parent.depth + 1 if parent is not None else 1

    def clean(self) -> None:
        import re

        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        if not re.match(LOCATION_CODE_PATTERN, self.code):
            refuse(
                "code",
                _(
                    "Use a short code without spaces, e.g. MAIN or MAIN-A-01 (letters, digits, "
                    "dot, dash or underscore; 32 characters at most)."
                ),
                "inventory.location.code",
            )
        else:
            taken = (
                Location._base_manager.filter(
                    organisation_id=self.organisation_id,
                    code__iexact=self.code,
                    deleted_at__isnull=True,
                )
                .exclude(pk=self.pk)
                .first()
            )
            if taken is not None:
                refuse(
                    "code",
                    _("The code %(code)s is already used by the location %(name)s.")
                    % {"code": self.code, "name": taken.name},
                    "inventory.location.code_taken",
                )
        if not self.name:
            refuse("name", _("Give the location a name."), "inventory.location.name_required")
        if self.status not in LocationStatus.values:
            refuse("status", _("Choose active or archived."), "inventory.location.status")
        self._clean_parent(refuse)
        if self.is_archived and self.pk is not None and self._archiving():
            self._clean_archive()
        if self.is_default:
            if self.status != LocationStatus.ACTIVE:
                refuse(
                    "is_default",
                    _(
                        "An archived location can't be the default. Make another location the "
                        "default first."
                    ),
                    "inventory.location.default_archived",
                )
            other = (
                Location._base_manager.filter(
                    organisation_id=self.organisation_id,
                    is_default=True,
                    deleted_at__isnull=True,
                )
                .exclude(pk=self.pk)
                .first()
            )
            if other is not None:
                refuse(
                    "is_default",
                    _(
                        "%(name)s is already the default location. Use “Make default” to move "
                        "the default here."
                    )
                    % {"name": other.name},
                    "inventory.location.default_taken",
                )
        if errors:
            raise InventoryError(errors)

    def _archiving(self) -> bool:
        before = Location._base_manager.filter(pk=self.pk).values_list("status", flat=True).first()
        return before == LocationStatus.ACTIVE

    def _clean_archive(self) -> None:
        """H-03-T07: an archived location holds no stock and has no active location inside.
        ``numo9.inventory.locations.archive_location`` archives a subtree bottom-up and moves the
        default first."""
        holding = StockLevel._base_manager.filter(location_id=self.pk).exclude(qty_on_hand=0)
        quantities = list(holding.values_list("qty_on_hand", flat=True))
        if quantities:
            from .stock import format_qty

            params = {"name": self.name, "code": self.code, "count": len(quantities)}
            if all(q > 0 for q in quantities):
                message = _(
                    "%(name)s (%(code)s) holds %(qty)s units of %(count)s items, so it can't be "
                    "archived yet. Transfer the stock to another location or adjust it to zero, "
                    "then archive it."
                ) % {**params, "qty": format_qty(sum(quantities, Decimal(0)))}
            else:
                message = (
                    _(
                        "%(name)s (%(code)s) has stock of %(count)s items, some of it "
                        "back-ordered (below zero), so it can't be archived yet. Receive, "
                        "transfer or adjust the stock to zero, then archive it."
                    )
                    % params
                )
            raise LocationHasStock(message, code="inventory.location.has_stock")
        inside = (
            Location._base_manager.filter(
                parent_id=self.pk, status=LocationStatus.ACTIVE, deleted_at__isnull=True
            )
            .order_by("code")
            .first()
        )
        if inside is not None:
            raise InventoryError.on(
                "status",
                _(
                    "%(inside)s is inside %(name)s and still active: archive the locations "
                    "inside it first, or archive %(name)s with everything inside it."
                )
                % {"inside": inside.name, "name": self.name},
                "inventory.location.active_inside",
            )

    def _clean_parent(self, refuse: Any) -> None:
        parent = self.parent if self.parent_id is not None else None
        if parent is None:
            return
        if parent.organisation_id != self.organisation_id or parent.deleted_at is not None:
            refuse(
                "parent", _("Choose a location of this organisation."), "inventory.location.parent"
            )
            return
        if self.pk is not None and (
            parent.pk == self.pk or any(a.pk == self.pk for a in parent.ancestors())
        ):
            refuse(
                "parent",
                _("%(name)s can't be inside itself or inside a location within it.")
                % {"name": self.name},
                "inventory.location.into_itself",
            )
            return
        if parent.is_archived and not self.is_archived:
            refuse(
                "parent",
                _("%(parent)s is archived: choose an active location, or restore it first.")
                % {"parent": parent.name},
                "inventory.location.parent_archived",
            )
        height = self.subtree_height() if self.pk is not None else 1
        if parent.depth + height > LOCATION_MAX_DEPTH:
            refuse(
                "parent",
                _(
                    "Locations go %(max)s levels deep at most (warehouse, zone, bin): %(name)s "
                    "can't go inside %(parent)s."
                )
                % {"max": LOCATION_MAX_DEPTH, "name": self.name, "parent": parent.name},
                "inventory.location.too_deep",
            )

    def save(self, *args: Any, **kwargs: Any) -> None:
        from django.db import transaction

        self.normalise()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = list({*update_fields, "depth", "archived_at"})
        if update_fields is None or set(update_fields) - {"updated_at", "deleted_at"}:
            self.clean()
        moved = self.pk is not None and self._parent_changed()
        with transaction.atomic():
            super().save(*args, **kwargs)
            if moved:
                self._redepth_children()

    def _parent_changed(self) -> bool:
        before = (
            Location._base_manager.filter(pk=self.pk).values_list("parent_id", flat=True).first()
        )
        return before != self.parent_id

    def _redepth_children(self) -> None:
        """A moved location carries its subtree: the levels inside follow its new depth."""
        frontier, depth = [self.pk], self.depth
        while frontier:
            depth += 1
            children = Location._base_manager.filter(parent_id__in=frontier)
            children.update(depth=depth)
            frontier = list(children.values_list("pk", flat=True))


class StockLevel(OrgOwnedModel):
    """The cached quantities of an item at a location (H-03-T03); see the module docstring.

    Not audited row by row: every change of ``qty_on_hand`` comes from a stock movement, and the
    movement is the record (H-04). ``updated_at`` is the time of the last change.
    """

    item = models.ForeignKey(
        "items.Item", on_delete=models.PROTECT, related_name="stock_levels", verbose_name=_("item")
    )
    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="stock_levels", verbose_name=_("location")
    )
    qty_on_hand = models.DecimalField(
        _("quantity on hand"),
        max_digits=QTY_DIGITS,
        decimal_places=QTY_PLACES,
        default=Decimal(0),
        db_default=Decimal(0),
    )
    qty_reserved = models.DecimalField(
        _("quantity reserved"),
        max_digits=QTY_DIGITS,
        decimal_places=QTY_PLACES,
        default=Decimal(0),
        db_default=Decimal(0),
    )
    qty_on_order = models.DecimalField(
        _("quantity on order"),
        max_digits=QTY_DIGITS,
        decimal_places=QTY_PLACES,
        default=Decimal(0),
        db_default=Decimal(0),
    )

    class Meta:
        ordering = ("item_id", "location_id")
        verbose_name = _("stock level")
        verbose_name_plural = _("stock levels")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("item", "location"), name="inventory_stocklevel_item_location"
            ),
            models.CheckConstraint(
                condition=models.Q(qty_reserved__gte=0),
                name="inventory_stocklevel_reserved_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(qty_on_order__gte=0),
                name="inventory_stocklevel_on_order_not_negative",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # The on-hand pivot and the archive guard read a location's rows.
            models.Index(fields=("organisation", "location"), name="inventory_stock_loc_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.item_id} @ {self.location_id}: {self.qty_on_hand}"

    @property
    def qty_available(self) -> Decimal:
        """On hand − reserved (can be negative with back-ordering)."""
        return Decimal(self.qty_on_hand) - Decimal(self.qty_reserved)

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        item = self.item if self.item_id is not None else None
        if item is not None and item.organisation_id != self.organisation_id:
            errors["item"] = [
                ValidationError(_("Choose an item of this organisation."), "inventory.stock.item")
            ]
        location = self.location if self.location_id is not None else None
        if location is not None and location.organisation_id != self.organisation_id:
            errors["location"] = [
                ValidationError(
                    _("Choose a location of this organisation."), "inventory.stock.location"
                )
            ]
        if errors:
            raise InventoryError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
        super().save(*args, **kwargs)


# ---- stock movements (H-04) -----------------------------------------------------------------

#: Unit costs: Decimal(18, 6) per base unit (a per-base price has 6 decimals, H-02-T08).
COST_DIGITS = 18
COST_PLACES = 6


class MovementType(models.TextChoices):
    """What a movement is (H-04). The sign of the quantity says in or out; a reversal has the
    type of the movement it reverses and the opposite sign."""

    RECEIPT = "receipt", _("Receipt")
    ISSUE = "issue", _("Issue")
    ADJUSTMENT = "adjustment", _("Adjustment")
    TRANSFER_OUT = "transfer_out", _("Transfer out")
    TRANSFER_IN = "transfer_in", _("Transfer in")
    ASSEMBLY_ISSUE = "assembly_issue", _("Assembly component issue")
    ASSEMBLY_RECEIPT = "assembly_receipt", _("Assembly finished receipt")
    #: Value without quantity (H-05, ADR-0011 §3): a cost correction of an earlier movement
    #: (back-order filled, back-dated recalculation) or landed cost on stock on hand.
    REVALUATION = "revaluation", _("Cost revaluation")


class CostBasis(models.TextChoices):
    """Where a movement's cost came from (H-05, ADR-0011 §3) — what a recalculation may
    re-cost (``costing``, ``transfer``) and what it keeps (the rest)."""

    DOCUMENT = "document", _("Document cost")
    COSTING = "costing", _("Costing method")
    REVERSAL = "reversal", _("Reversed movement's cost")
    TRANSFER = "transfer", _("Transferred cost")
    CORRECTION = "correction", _("Cost correction")
    LANDED_COST = "landed_cost", _("Landed cost")


class StockMovement(OrgOwnedModel):
    """One change of stock (H-04-T02); see the module docstring. Created only by
    ``numo9.inventory.movements.MovementService``; never updated or deleted (database trigger).
    """

    item = models.ForeignKey(
        "items.Item",
        on_delete=models.PROTECT,
        related_name="stock_movements",
        verbose_name=_("item"),
    )
    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="movements", verbose_name=_("location")
    )
    date = models.DateField(_("date"))
    type = models.CharField(_("type"), max_length=20, choices=MovementType.choices)
    base_qty = models.DecimalField(
        _("quantity (base unit)"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES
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
    #: The document the movement came from: ``purchases.goods_receipt``, ``purchases.bill``,
    #: ``sales.invoice_revision``, ``sales.credit_note``, ``inventory.adjustment``,
    #: ``inventory.transfer``… with its public id, and the document line when there is one.
    source_type = models.CharField(_("source document type"), max_length=60, blank=True)
    source_id = models.CharField(_("source document"), max_length=64, blank=True)
    source_line_id = models.CharField(_("source line"), max_length=64, blank=True)
    journal_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stock_movements",
        verbose_name=_("journal"),
    )
    reversal_of = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reversed_by",
        verbose_name=_("reverses"),
    )
    #: Batch and serial references (H-06 tracks batches and serial numbers).
    batch_ref = models.CharField(  # noqa: DJ001 — NULL: no batch, distinct from ""
        _("batch"), max_length=64, null=True, blank=True
    )
    serial_ref = models.CharField(  # noqa: DJ001 — NULL: no serial number
        _("serial number"), max_length=64, null=True, blank=True
    )
    description = models.CharField(_("description"), max_length=300, blank=True)
    #: H-05: where the cost came from, and for a revaluation the movement it belongs to (the
    #: corrected movement, or the receipt a landed cost is added to).
    cost_basis = models.CharField(
        _("cost basis"),
        max_length=12,
        choices=CostBasis.choices,
        default=CostBasis.DOCUMENT,
        db_default=CostBasis.DOCUMENT,
    )
    adjusts = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="cost_adjustments",
        verbose_name=_("adjusts"),
    )

    class Meta:
        ordering = ("date", "id")
        verbose_name = _("stock movement")
        verbose_name_plural = _("stock movements")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=~models.Q(base_qty=0) | models.Q(type="revaluation"),
                name="inventory_movement_qty_not_zero",
            ),
            models.CheckConstraint(
                condition=~models.Q(type="revaluation") | models.Q(base_qty=0, unit_cost=0),
                name="inventory_movement_revaluation_value_only",
            ),
            models.CheckConstraint(
                condition=models.Q(cost_basis__in=CostBasis.values),
                name="inventory_movement_cost_basis_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_cost__gte=0), name="inventory_movement_cost_not_negative"
            ),
            models.CheckConstraint(
                condition=models.Q(base_qty__gt=0, total_cost__gte=0)
                | models.Q(base_qty__lt=0, total_cost__lte=0)
                | models.Q(base_qty=0),
                name="inventory_movement_total_sign",
            ),
            models.CheckConstraint(
                condition=models.Q(type__in=MovementType.values),
                name="inventory_movement_type_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(reversal_of=models.F("pk")),
                name="inventory_movement_not_own_reversal",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # On hand as at a date = Σ base_qty up to the date (H-03-T06): an index-only scan.
            models.Index(
                fields=("organisation", "item", "location", "date"),
                include=("base_qty",),
                name="inventory_movement_asof_idx",
            ),
            # Drill from a document to its movements (H-04-T16).
            models.Index(
                fields=("organisation", "source_type", "source_id"),
                name="inventory_movement_source_idx",
            ),
        ]
        triggers: ClassVar[list[Any]] = [
            # Append-only (H-04-T02): corrections are reversals, never edits or deletes.
            pgtrigger.Protect(
                name="append_only",
                operation=pgtrigger.Update | pgtrigger.Delete,
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_type_display()} {self.base_qty} × {self.item_id} @ {self.location_id}"

    @property
    def is_reversal(self) -> bool:
        return self.reversal_of_id is not None

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise InventoryError(
                _("A stock movement can't be changed: reverse it instead."),
                code="inventory.movement.append_only",
            )
        super().save(*args, **kwargs)


# ---- stock documents (H-04-T03) ---------------------------------------------------------------


class StockDocumentStatus(models.TextChoices):
    """A stock adjustment or transfer: a draft until posted (movements and journal), then
    posted; a posted document is corrected by reversing it (H-04-T12), never edited."""

    DRAFT = "draft", _("Draft")
    POSTED = "posted", _("Posted")
    REVERSED = "reversed", _("Reversed")


class StockDocument(AuditedModel, OrgOwnedModel):
    """What adjustments and transfers share: number (given when posted: ``ADJ-0001`` /
    ``TRF-0001``), date, reference, notes, status, who posted and reversed it and when, why it was
    reversed, and ``version`` (bumped on every saved change: the editors' optimistic check)."""

    number = models.CharField(_("number"), max_length=20, blank=True, default="")
    date = models.DateField(_("date"))
    reference = models.CharField(_("reference"), max_length=100, blank=True)
    notes = models.TextField(_("notes"), blank=True)
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=StockDocumentStatus.choices,
        default=StockDocumentStatus.DRAFT,
    )
    posted_at = models.DateTimeField(_("posted"), null=True, blank=True)
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("posted by"),
    )
    reversed_at = models.DateTimeField(_("reversed"), null=True, blank=True)
    reversed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reversed by"),
    )
    reversal_reason = models.TextField(_("reason for the reversal"), blank=True)
    reversal_date = models.DateField(_("reversal date"), null=True, blank=True)
    version = models.PositiveIntegerField(_("version"), default=1)

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return self.number or str(_("Draft"))

    def audit_label(self) -> str:
        return str(self)

    def audit_action(self, verb: str) -> str:
        """Posting and reversing read as their own actions in the audit log (H-04-T19):
        ``inventory.stockadjustment.posted`` / ``.reversed``."""
        return super().audit_action(getattr(self, "_audit_verb", None) or verb)

    def _audit_write(
        self, adding: bool, before: dict[str, Any] | None, after: dict[str, Any]
    ) -> None:
        verb = None
        if not adding and before is not None and before.get("status") != after.get("status"):
            verbs: dict[Any, str] = {
                StockDocumentStatus.POSTED: "posted",
                StockDocumentStatus.REVERSED: "reversed",
            }
            verb = verbs.get(after.get("status"))
        self._audit_verb = verb
        try:
            super()._audit_write(adding, before, after)
        finally:
            self._audit_verb = None

    @property
    def is_draft(self) -> bool:
        return self.status == StockDocumentStatus.DRAFT

    @classmethod
    def document_constraints(cls, prefix: str) -> list[models.BaseConstraint]:
        return [
            models.UniqueConstraint(
                "organisation",
                "number",
                condition=~models.Q(number=""),
                name=f"{prefix}_number_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=StockDocumentStatus.values),
                name=f"{prefix}_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status=StockDocumentStatus.DRAFT)
                | (~models.Q(number="") & models.Q(posted_at__isnull=False)),
                name=f"{prefix}_posted_numbered",
            ),
        ]


class StockDocumentLine(OrgOwnedModel):
    """A line: the item, the quantity as typed in a unit of the item (``entered_unit``, else its
    base unit) and the quantity in the base unit (``base_qty``, computed on save by the item's
    unit conversions, H-02)."""

    position = models.PositiveIntegerField(_("position"), default=0)
    item = models.ForeignKey(
        "items.Item", on_delete=models.PROTECT, related_name="+", verbose_name=_("item")
    )
    entered_unit = models.ForeignKey(
        "items.Unit",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("unit"),
    )
    quantity = models.DecimalField(_("quantity"), max_digits=18, decimal_places=4)
    base_qty = models.DecimalField(
        _("base quantity"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES, null=True, blank=True
    )
    description = models.CharField(_("description"), max_length=300, blank=True)
    #: H-06-T05: the batches / serial numbers of a batch- or serial-tracked item —
    #: ``{"batches": [{"number", "qty", "mfg_date", "expiry_date"}], "serials": [...]}``
    #: (``numo9.inventory.tracking.Tracking``); empty for other items.
    tracking = models.JSONField(
        _("batches and serial numbers"),
        default=dict,
        blank=True,
        db_default=models.Value({}, models.JSONField()),
    )

    class Meta:
        abstract = True
        ordering = ("position", "id")

    def compute_base(self) -> None:
        """``base_qty`` from the quantity and unit (H-02 converter); refused without a path."""
        from numo9.items.units import UnitConverter, UnitError, base_quantity

        item = self.item
        base = item.base_unit if item.base_unit_id is not None else None
        if base is None:
            self.base_qty = Decimal(self.quantity)
            return
        if self.entered_unit_id is None:
            self.entered_unit = base
        try:
            conversion = UnitConverter(self.organisation_id, item).convert(self.entered_unit, base)
        except UnitError as error:
            raise InventoryError.on("entered_unit", error.message, error.code) from error
        self.base_qty, _residual = base_quantity(
            self.quantity, conversion.ratio, int(item.quantity_precision)
        )

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.compute_base()
        super().save(*args, **kwargs)


class ReasonCode(models.TextChoices):
    """The seeded adjustment reasons (H-04-T04); organisations may add their own codes."""

    COUNT = "count", _("Stock count")
    DAMAGE = "damage", _("Damage")
    EXPIRY = "expiry", _("Expiry")
    WRITE_DOWN = "write_down", _("Write-down")
    OPENING = "opening", _("Opening stock")
    OTHER = "other", _("Other")


class AdjustmentReason(AuditedModel, OrgOwnedModel):
    """Why stock is adjusted (H-04-T04): a code, a name and the account the adjustment posts
    against (Dr/Cr Inventory vs this account). Every organisation gets the six system reasons
    (``numo9.inventory.reasons.ensure_reasons``): count, damage, expiry and write-down and other
    post to *Inventory adjustments* (5040, else cost of goods sold); opening stock posts to the
    *Conversion balances suspense* account of the opening balances (C-05). A reason without an
    account takes that default when an adjustment is posted."""

    code = models.CharField(_("code"), max_length=32)
    name = models.CharField(_("name"), max_length=80)
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("account"),
    )
    is_system = models.BooleanField(_("system reason"), default=False)
    is_active = models.BooleanField(_("active"), default=True)
    position = models.PositiveSmallIntegerField(_("position"), default=0)

    class Meta:
        ordering = ("position", "code")
        verbose_name = _("adjustment reason")
        verbose_name_plural = _("adjustment reasons")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                "code",
                condition=models.Q(deleted_at__isnull=True),
                name="inventory_reason_code_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(code__regex=r"^[a-z][a-z0-9_]{0,31}$"),
                name="inventory_reason_code_format",
            ),
        ]

    def __str__(self) -> str:
        return self.label

    def audit_label(self) -> str:
        return self.label

    @property
    def label(self) -> str:
        """The system reasons' names in the person's language; others as entered."""
        if self.is_system and self.code in ReasonCode.values:
            return str(ReasonCode(self.code).label)
        return self.name


class StockAdjustment(StockDocument):
    """A stock adjustment (H-04-T03): + / − quantities of items at one location for a reason
    (H-04-T04: count, damage, expiry, write-down, opening, other), posted against the reason's
    account. Its journal is ``journal_entry``; its reversal's is ``reversal_entry``."""

    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="+", verbose_name=_("location")
    )
    #: Required to post (H-04-T04); a draft may be saved without it.
    reason = models.ForeignKey(
        AdjustmentReason,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reason"),
    )
    journal_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal"),
    )
    reversal_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reversal journal"),
    )

    class Meta:
        ordering = ("-date", "-id")
        verbose_name = _("stock adjustment")
        verbose_name_plural = _("stock adjustments")
        constraints: ClassVar[list[models.BaseConstraint]] = StockDocument.document_constraints(
            "inventory_adjustment"
        )


class StockAdjustmentLine(StockDocumentLine):
    """A line of an adjustment: a signed quantity (+ found / received, − lost / written off)
    and, for a positive line, an optional unit cost per base unit (else costing decides)."""

    adjustment = models.ForeignKey(
        StockAdjustment,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name=_("adjustment"),
    )
    unit_cost = models.DecimalField(
        _("unit cost"),
        max_digits=COST_DIGITS,
        decimal_places=COST_PLACES,
        null=True,
        blank=True,
    )

    class Meta(StockDocumentLine.Meta):
        verbose_name = _("stock adjustment line")
        verbose_name_plural = _("stock adjustment lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(unit_cost__isnull=True) | models.Q(unit_cost__gte=0),
                name="inventory_adjustmentline_cost_not_negative",
            ),
        ]


class StockTransfer(StockDocument):
    """A transfer of stock between two locations (H-04-T03): each line becomes a paired
    transfer-out / transfer-in movement (H-04-T11). The two locations differ (database check)."""

    from_location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="+", verbose_name=_("from")
    )
    to_location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="+", verbose_name=_("to")
    )

    class Meta:
        ordering = ("-date", "-id")
        verbose_name = _("stock transfer")
        verbose_name_plural = _("stock transfers")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            *StockDocument.document_constraints("inventory_transfer"),
            models.CheckConstraint(
                condition=~models.Q(from_location=models.F("to_location")),
                name="inventory_transfer_locations_differ",
            ),
        ]


class StockTransferLine(StockDocumentLine):
    transfer = models.ForeignKey(
        StockTransfer, on_delete=models.CASCADE, related_name="lines", verbose_name=_("transfer")
    )

    class Meta(StockDocumentLine.Meta):
        verbose_name = _("stock transfer line")
        verbose_name_plural = _("stock transfer lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="inventory_transferline_quantity_positive"
            ),
        ]


class GrniClearing(OrgOwnedModel):
    """One clearing of Goods received not invoiced for a purchase order line (H-04-T06): the
    value of received-and-billed stock moved from GRNI to the account the supplier's bill
    debited (``account``) — Dr GRNI / Cr that account — by the ``journal_entry`` it posted, or
    the opposite (a negative ``amount``) when a bill is voided or a receipt reversed. The
    cleared value of a line is the sum of its rows; ``numo9.inventory.hooks.settle_grni`` keeps
    it equal to the value received that has been billed. Append-only."""

    po_line = models.ForeignKey(
        "purchases.PurchaseOrderLine",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("PO line"),
    )
    bill_line = models.ForeignKey(
        "purchases.BillLine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("bill line"),
    )
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("account cleared to"),
    )
    date = models.DateField(_("date"))
    qty = models.DecimalField(
        _("quantity cleared"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES
    )
    amount = models.DecimalField(_("amount cleared"), max_digits=18, decimal_places=2)
    journal_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal"),
    )

    class Meta:
        ordering = ("date", "id")
        verbose_name = _("GRNI clearing")
        verbose_name_plural = _("GRNI clearings")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "po_line"), name="inventory_grni_line_idx"),
        ]
        triggers: ClassVar[list[Any]] = [
            pgtrigger.Protect(name="append_only", operation=pgtrigger.Update | pgtrigger.Delete),
        ]

    def __str__(self) -> str:
        return f"GRNI {self.amount} @ {self.po_line_id}"


class CreditNoteReturn(OrgOwnedModel):
    """A credit-note line whose goods come back into stock (H-04-T10): the line (one return per
    line) and the location they go back to. Lines without one credit money only. When the credit
    note is approved the return is a negative issue (``numo9.inventory.sales_hooks``)."""

    line = models.OneToOneField(
        "sales.CreditNoteLine",
        on_delete=models.CASCADE,
        related_name="stock_return",
        verbose_name=_("credit note line"),
    )
    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="+", verbose_name=_("location")
    )

    class Meta:
        verbose_name = _("credit note return")
        verbose_name_plural = _("credit note returns")

    def __str__(self) -> str:
        return f"{self.line_id} → {self.location_id}"


# ---- costing (H-05) ---------------------------------------------------------------------------


class CostingMethod(models.TextChoices):
    """How stock is valued (H-05, ADR-0011): moving weighted average (default) or FIFO layers."""

    AVERAGE = "average", _("Moving average")
    FIFO = "fifo", _("FIFO (first in, first out)")


class CostingSettings(AuditedModel, OrgOwnedModel):
    """The costing setting of an organisation from a date (H-05-T03): the ``method`` (moving
    average or FIFO) and the scope (``per_location``: one cost per item and location, else one per
    item across the organisation). Rows are a dated history: the row with the latest
    ``effective_from`` on or before a movement's date is in force for it; without any row the
    organisation costs at moving average, organisation-wide. A change takes effect only on the
    first day of a fiscal year and never on or before a date that already has stock movements
    (``numo9.inventory.costing_settings.change_costing``); every change is audited."""

    method = models.CharField(
        _("costing method"),
        max_length=10,
        choices=CostingMethod.choices,
        default=CostingMethod.AVERAGE,
    )
    per_location = models.BooleanField(_("cost each location separately"), default=False)
    effective_from = models.DateField(_("effective from"))

    class Meta:
        ordering = ("effective_from",)
        verbose_name = _("costing setting")
        verbose_name_plural = _("costing settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                "effective_from",
                condition=models.Q(deleted_at__isnull=True),
                name="inventory_costing_settings_date_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(method__in=CostingMethod.values),
                name="inventory_costing_settings_method_valid",
            ),
        ]

    def __str__(self) -> str:
        scope = " per location" if self.per_location else ""
        return f"{self.method}{scope} from {self.effective_from}"

    def audit_label(self) -> str:
        return _("Costing from %(date)s") % {"date": self.effective_from.isoformat()}


class ItemCost(OrgOwnedModel):
    """The costing state of an item in a scope (H-05-T04, ADR-0011 §3): per item and location
    under location costing, per item (``location`` empty) otherwise. A **cache** of the cost
    machine after the item's latest movement, rebuilt from the movements whenever it is missing,
    stale (another setting in force) or after a back-dated change — never typed.

    - ``quantity`` / ``value`` — Σ base quantity and Σ effective cost of the scope's movements
      under the setting in force (``value`` is the inventory value: the tie-out's valuation);
    - ``avg_cost`` — value ÷ quantity (6 decimals) while quantity > 0, else the last known cost;
    - ``last_cost`` — the cost a back-ordered issue is provisionally valued at;
    - ``backorders`` — issues not yet covered by a receipt: ``[{"movement", "qty", "value"}]``,
      oldest first (H-05-T10);
    - ``method`` / ``regime_start`` — the setting the state was built under (stale when they
      differ from the one in force).
    """

    item = models.ForeignKey(
        "items.Item", on_delete=models.CASCADE, related_name="+", verbose_name=_("item")
    )
    location = models.ForeignKey(
        Location,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("location"),
    )
    method = models.CharField(
        _("costing method"),
        max_length=10,
        choices=CostingMethod.choices,
        default=CostingMethod.AVERAGE,
    )
    regime_start = models.DateField(_("setting in force from"), null=True, blank=True)
    quantity = models.DecimalField(
        _("quantity"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES, default=Decimal(0)
    )
    value = models.DecimalField(_("value"), max_digits=18, decimal_places=2, default=Decimal(0))
    avg_cost = models.DecimalField(
        _("average cost"), max_digits=COST_DIGITS, decimal_places=COST_PLACES, default=Decimal(0)
    )
    last_cost = models.DecimalField(
        _("last known cost"),
        max_digits=COST_DIGITS,
        decimal_places=COST_PLACES,
        default=Decimal(0),
    )
    backorders = models.JSONField(_("back-ordered issues"), default=list, blank=True)

    class Meta:
        verbose_name = _("item cost")
        verbose_name_plural = _("item costs")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("item", "location"),
                condition=models.Q(location__isnull=False),
                name="inventory_itemcost_item_location",
            ),
            models.UniqueConstraint(
                fields=("item",),
                condition=models.Q(location__isnull=True),
                name="inventory_itemcost_item_pooled",
            ),
            models.CheckConstraint(
                condition=models.Q(avg_cost__gte=0, last_cost__gte=0),
                name="inventory_itemcost_costs_not_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_id} @ {self.location_id or '*'}: {self.quantity} = {self.value}"


class CostLayer(OrgOwnedModel):
    """A FIFO cost layer (H-05-T05, ADR-0011 §2): the goods one receipt brought into a scope
    (item, and location under location costing) that are not yet issued. Issues consume the
    oldest open layer first (``date``, then ``sequence``); a layer's value is what is left of the
    receipt's cost, so Σ layer values is the FIFO inventory value. Like ``ItemCost`` a cache of the
    cost machine, rebuilt from movements — ``receipt_movement`` is empty for the opening layer of
    a setting change (average → FIFO) and for value-only layers (landed cost with nothing on hand).
    """

    item = models.ForeignKey(
        "items.Item", on_delete=models.CASCADE, related_name="+", verbose_name=_("item")
    )
    location = models.ForeignKey(
        Location,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("location"),
    )
    receipt_movement = models.ForeignKey(
        StockMovement,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="cost_layers",
        verbose_name=_("receipt"),
    )
    date = models.DateField(_("date"))
    sequence = models.PositiveIntegerField(_("sequence"), default=0)
    qty_in = models.DecimalField(
        _("quantity received"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES
    )
    qty_remaining = models.DecimalField(
        _("quantity remaining"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES
    )
    unit_cost = models.DecimalField(
        _("unit cost"), max_digits=COST_DIGITS, decimal_places=COST_PLACES, default=Decimal(0)
    )
    value_remaining = models.DecimalField(
        _("value remaining"), max_digits=18, decimal_places=2, default=Decimal(0)
    )

    class Meta:
        ordering = ("item_id", "location_id", "date", "sequence")
        verbose_name = _("cost layer")
        verbose_name_plural = _("cost layers")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(qty_remaining__gte=0, qty_in__gte=models.F("qty_remaining")),
                name="inventory_costlayer_remaining_within_received",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_cost__gte=0), name="inventory_costlayer_cost_not_negative"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "item", "location", "date", "sequence"),
                name="inventory_costlayer_fifo_idx",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.item_id} @ {self.location_id or '*'}: {self.qty_remaining} @ {self.unit_cost}"
        )


class LandedCostBasis(models.TextChoices):
    """How a landed cost is spread over the receipts (H-05-T11)."""

    VALUE = "value", _("By value")
    QUANTITY = "quantity", _("By quantity")
    WEIGHT = "weight", _("By weight")


class LandedCostStatus(models.TextChoices):
    APPLIED = "applied", _("Applied")
    REVERSED = "reversed", _("Reversed")


class LandedCostAllocation(AuditedModel, OrgOwnedModel):
    """A bill line's landed cost (freight, duty, brokerage, insurance) allocated to the goods it
    brought in (H-05-T11, ADR-0011 §6): ``amount`` (base currency, the line's net at the bill's
    rate) spread over goods-receipt movements by ``basis``. The part of each receipt still on hand
    is a landed-cost revaluation (Dr Inventory), the part already sold Dr COGS, both Cr the bill
    line's account, in one ``journal_entry`` dated ``date``. One applied allocation per bill line;
    a reversal (bill void, or by hand) reverses its journal and revaluations."""

    bill_line = models.ForeignKey(
        "purchases.BillLine",
        on_delete=models.PROTECT,
        related_name="landed_costs",
        verbose_name=_("bill line"),
    )
    basis = models.CharField(
        _("basis"), max_length=10, choices=LandedCostBasis.choices, default=LandedCostBasis.VALUE
    )
    amount = models.DecimalField(_("amount"), max_digits=18, decimal_places=2)
    date = models.DateField(_("date"))
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=LandedCostStatus.choices,
        default=LandedCostStatus.APPLIED,
    )
    journal_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal"),
    )
    reversal_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reversal journal"),
    )

    class Meta:
        verbose_name = _("landed cost allocation")
        verbose_name_plural = _("landed cost allocations")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("bill_line",),
                condition=models.Q(status="applied", deleted_at__isnull=True),
                name="inventory_landedcost_one_applied_per_line",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="inventory_landedcost_amount_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(basis__in=LandedCostBasis.values),
                name="inventory_landedcost_basis_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.amount} {self.basis} → bill line {self.bill_line_id}"

    def audit_label(self) -> str:
        return _("Landed cost %(amount)s") % {"amount": self.amount}


class LandedCostAllocationLine(OrgOwnedModel):
    """One receipt's share of a landed cost (H-05-T11): the basis value it was spread by (its
    value, quantity or the weight entered), the amount allocated (Σ = the allocation's amount,
    penny remainder to the largest line), split into on hand (``revaluation``) and sold."""

    allocation = models.ForeignKey(
        LandedCostAllocation,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name=_("allocation"),
    )
    receipt = models.ForeignKey(
        StockMovement,
        on_delete=models.PROTECT,
        related_name="landed_cost_shares",
        verbose_name=_("receipt"),
    )
    weight = models.DecimalField(
        _("weight"), max_digits=18, decimal_places=4, null=True, blank=True
    )
    basis_value = models.DecimalField(
        _("basis value"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES
    )
    amount = models.DecimalField(_("amount"), max_digits=18, decimal_places=2)
    on_hand_qty = models.DecimalField(
        _("quantity on hand"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES, default=Decimal(0)
    )
    on_hand_amount = models.DecimalField(
        _("to inventory"), max_digits=18, decimal_places=2, default=Decimal(0)
    )
    sold_amount = models.DecimalField(
        _("to cost of goods sold"), max_digits=18, decimal_places=2, default=Decimal(0)
    )
    revaluation = models.ForeignKey(
        StockMovement,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("revaluation"),
    )

    class Meta:
        ordering = ("allocation_id", "pk")
        verbose_name = _("landed cost share")
        verbose_name_plural = _("landed cost shares")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(amount=models.F("on_hand_amount") + models.F("sold_amount")),
                name="inventory_landedcostline_split_adds_up",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.amount} → {self.receipt_id}"


# ---- batches and serial numbers (H-06) --------------------------------------------------------


class Batch(OrgOwnedModel):
    """A batch / lot of a batch-tracked item (H-06-T03): its number (unique per item; the same
    number on two items is two batches), manufacture date and expiry date. Created by the first
    receipt that names it (``numo9.inventory.tracking``); its quantity per location is
    ``BatchLevel``. Issues pick batches first-expiry-first-out (H-06-T07)."""

    item = models.ForeignKey(
        "items.Item", on_delete=models.PROTECT, related_name="batches", verbose_name=_("item")
    )
    number = models.CharField(_("batch number"), max_length=64)
    mfg_date = models.DateField(_("manufacture date"), null=True, blank=True)
    expiry_date = models.DateField(_("expiry date"), null=True, blank=True)
    #: H-06-T09: the expiry alert last sent — ``expiring`` / ``expired`` and the expiry date it
    #: was for (each alert once per expiry date; ``numo9.inventory.expiry``).
    alerted_state = models.CharField(_("expiry alert sent"), max_length=10, blank=True)
    alerted_for = models.DateField(_("expiry alert for"), null=True, blank=True)

    class Meta:
        ordering = ("item_id", "expiry_date", "number")
        verbose_name = _("batch")
        verbose_name_plural = _("batches")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "item", "number"), name="inventory_batch_item_number"
            ),
            models.CheckConstraint(
                condition=~models.Q(number=""), name="inventory_batch_number_not_blank"
            ),
            models.CheckConstraint(
                condition=models.Q(mfg_date__isnull=True)
                | models.Q(expiry_date__isnull=True)
                | models.Q(expiry_date__gte=models.F("mfg_date")),
                name="inventory_batch_expiry_after_mfg",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # First-expiry-first-out and the expiry alerts read batches by item and expiry.
            models.Index(
                fields=("organisation", "item", "expiry_date"), name="inventory_batch_expiry_idx"
            ),
        ]

    def __str__(self) -> str:
        return self.number

    def expiry_state(self, today: Any) -> str:
        """``expired`` (expiry date before ``today``), ``soon`` (within 30 days), else ``ok``
        — the chips: red / amber / none (H-06 UI notes)."""
        if self.expiry_date is None:
            return "ok"
        if self.expiry_date < today:
            return "expired"
        return "soon" if (self.expiry_date - today).days <= EXPIRY_SOON_DAYS else "ok"


#: An expiry chip turns amber this many days before the expiry date (H-06 UI notes).
EXPIRY_SOON_DAYS = 30


class BatchLevel(OrgOwnedModel):
    """The quantity of a batch at a location (H-06-T03), in the item's base unit: the sum of the
    batch's movement links there, changed only with the movement (``numo9.inventory.tracking``)
    under a row lock. Never negative (database check: batch quantity per location ≥ 0)."""

    batch = models.ForeignKey(
        Batch, on_delete=models.PROTECT, related_name="levels", verbose_name=_("batch")
    )
    item = models.ForeignKey(
        "items.Item", on_delete=models.PROTECT, related_name="+", verbose_name=_("item")
    )
    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="+", verbose_name=_("location")
    )
    qty = models.DecimalField(
        _("quantity"),
        max_digits=QTY_DIGITS,
        decimal_places=QTY_PLACES,
        default=Decimal(0),
        db_default=Decimal(0),
    )

    class Meta:
        ordering = ("batch_id", "location_id")
        verbose_name = _("batch level")
        verbose_name_plural = _("batch levels")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("batch", "location"), name="inventory_batchlevel_batch_location"
            ),
            models.CheckConstraint(
                condition=models.Q(qty__gte=0), name="inventory_batchlevel_qty_not_negative"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "item", "location"), name="inventory_batchlevel_item_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.batch_id} @ {self.location_id}: {self.qty}"


class SerialStatus(models.TextChoices):
    """Where a serial number is (H-06-T04): in stock (at one location), issued (sold, used in
    an assembly) or scrapped (written off by an adjustment)."""

    IN_STOCK = "in_stock", _("In stock")
    ISSUED = "issued", _("Issued")
    SCRAPPED = "scrapped", _("Scrapped")


class SerialNumber(OrgOwnedModel):
    """One unit of a serial-tracked item (H-06-T04): its number (unique per item; the same
    number on two items is allowed), status and — while in stock — the **one location** it is
    at (database check: a location exactly when in stock); quantity 1 by definition.
    ``last_movement`` is the movement that last moved it. Created by the receipt that brings it
    in; an issue marks it issued, a negative adjustment scrapped; a return (credit note, reversal)
    brings it back in stock (``numo9.inventory.tracking``)."""

    item = models.ForeignKey(
        "items.Item", on_delete=models.PROTECT, related_name="serials", verbose_name=_("item")
    )
    number = models.CharField(_("serial number"), max_length=64)
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=SerialStatus.choices,
        default=SerialStatus.IN_STOCK,
        db_default=SerialStatus.IN_STOCK,
    )
    location = models.ForeignKey(
        Location,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("location"),
    )
    last_movement = models.ForeignKey(
        StockMovement,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("last movement"),
    )

    class Meta:
        ordering = ("item_id", "number")
        verbose_name = _("serial number")
        verbose_name_plural = _("serial numbers")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "item", "number"), name="inventory_serial_item_number"
            ),
            models.CheckConstraint(
                condition=~models.Q(number=""), name="inventory_serial_number_not_blank"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=SerialStatus.values),
                name="inventory_serial_status_valid",
            ),
            # A serial is in one location exactly while it is in stock, nowhere otherwise.
            models.CheckConstraint(
                condition=models.Q(status=SerialStatus.IN_STOCK, location__isnull=False)
                | (~models.Q(status=SerialStatus.IN_STOCK) & models.Q(location__isnull=True)),
                name="inventory_serial_location_when_in_stock",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # The serials picker and the stock tab: an item's serials by status and location.
            models.Index(
                fields=("organisation", "item", "status", "location"),
                name="inventory_serial_status_idx",
            ),
        ]

    def __str__(self) -> str:
        return self.number


class StockMovementBatch(OrgOwnedModel):
    """Which batches a movement moved (H-06-T05): the batch and its signed quantity (same sign
    as the movement's; the links of a movement add up to its quantity). Written with the movement
    by ``numo9.inventory.tracking``; append-only like the movement (database trigger)."""

    movement = models.ForeignKey(
        StockMovement,
        on_delete=models.PROTECT,
        related_name="batch_links",
        verbose_name=_("movement"),
    )
    batch = models.ForeignKey(
        Batch, on_delete=models.PROTECT, related_name="movement_links", verbose_name=_("batch")
    )
    qty = models.DecimalField(_("quantity"), max_digits=QTY_DIGITS, decimal_places=QTY_PLACES)

    class Meta:
        ordering = ("movement_id", "id")
        verbose_name = _("movement batch")
        verbose_name_plural = _("movement batches")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("movement", "batch"), name="inventory_movementbatch_unique"
            ),
            models.CheckConstraint(
                condition=~models.Q(qty=0), name="inventory_movementbatch_qty_not_zero"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # Traceability: every movement of a batch (H-06-T08).
            models.Index(fields=("organisation", "batch"), name="inventory_movementbatch_idx"),
        ]
        triggers: ClassVar[list[Any]] = [
            pgtrigger.Protect(name="append_only", operation=pgtrigger.Update | pgtrigger.Delete),
        ]

    def __str__(self) -> str:
        return f"{self.movement_id}: {self.batch_id} × {self.qty}"


class StockMovementSerial(OrgOwnedModel):
    """Which serial numbers a movement moved (H-06-T05): one row per serial (quantity 1, the
    direction is the movement's sign). Append-only (database trigger)."""

    movement = models.ForeignKey(
        StockMovement,
        on_delete=models.PROTECT,
        related_name="serial_links",
        verbose_name=_("movement"),
    )
    serial = models.ForeignKey(
        SerialNumber,
        on_delete=models.PROTECT,
        related_name="movement_links",
        verbose_name=_("serial number"),
    )

    class Meta:
        ordering = ("movement_id", "id")
        verbose_name = _("movement serial number")
        verbose_name_plural = _("movement serial numbers")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("movement", "serial"), name="inventory_movementserial_unique"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # Traceability: every movement of a serial number (H-06-T08).
            models.Index(fields=("organisation", "serial"), name="inventory_movementserial_idx"),
        ]
        triggers: ClassVar[list[Any]] = [
            pgtrigger.Protect(name="append_only", operation=pgtrigger.Update | pgtrigger.Delete),
        ]

    def __str__(self) -> str:
        return f"{self.movement_id}: {self.serial_id}"


class LineTracking(OrgOwnedModel):
    """The batches / serial numbers chosen for a document line whose movement another module
    records (H-06-T05): a goods receipt's PO line, an invoice line, a credit-note line —
    ``source_type`` and ``source_line_id`` as on the movement. ``MovementService`` takes it when
    the line's movement is recorded without tracking of its own, and removes it (one use)."""

    source_type = models.CharField(_("source document type"), max_length=60)
    source_line_id = models.CharField(_("source line"), max_length=64)
    tracking = models.JSONField(_("batches and serial numbers"), default=dict)

    class Meta:
        verbose_name = _("line tracking")
        verbose_name_plural = _("line tracking")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "source_type", "source_line_id"),
                name="inventory_linetracking_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.source_type}:{self.source_line_id}"


class ExpiredPolicy(models.TextChoices):
    """What happens when an expired batch is issued (H-06-T07)."""

    WARN = "warn", _("Warn and allow")
    BLOCK = "block", _("Block")


class TrackingSettings(AuditedModel, OrgOwnedModel):
    """The organisation's batch settings (H-06-T07): issuing an expired batch warns (default) or
    is blocked; the expiry alert's days before expiry (H-06-T09, default 30, at most 365). One
    row per organisation, made on the first change (until then the defaults
    apply: ``numo9.inventory.fefo.tracking_settings``); every change is audited."""

    expired_policy = models.CharField(
        _("issuing an expired batch"),
        max_length=8,
        choices=ExpiredPolicy.choices,
        default=ExpiredPolicy.WARN,
        db_default=ExpiredPolicy.WARN,
    )
    #: H-06-T09: the daily expiry alert tells the bookkeepers this many days before a batch with
    #: stock expires (and once it has expired).
    expiry_alert_days = models.PositiveSmallIntegerField(
        _("expiry alert (days before)"),
        default=EXPIRY_SOON_DAYS,
        db_default=EXPIRY_SOON_DAYS,
    )
    #: H-07-T10: segregation of duties on stock takes — the person who counted (or submitted) a
    #: stock take can't approve it. On by default.
    stock_take_separate_approver = models.BooleanField(
        _("a different person approves stock takes"), default=True, db_default=True
    )

    class Meta:
        verbose_name = _("batch settings")
        verbose_name_plural = _("batch settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(deleted_at__isnull=True),
                name="inventory_trackingsettings_one_per_org",
            ),
            models.CheckConstraint(
                condition=models.Q(expired_policy__in=ExpiredPolicy.values),
                name="inventory_trackingsettings_policy_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(expiry_alert_days__lte=365),
                name="inventory_trackingsettings_alert_days_max",
            ),
        ]

    def __str__(self) -> str:
        return f"expired batches: {self.expired_policy}"

    def audit_label(self) -> str:
        return str(_("Batch settings"))


# ---- reorder rules, low-stock alerts and stock takes (H-07) ----------------------------------
# Defined in their own modules (kept apart from the H-03 … H-06 models) and registered here.
# ---- simple assemblies (H-08) — models in their own module, registered with the app here ------
# ---- and inventory analytics (H-09): the sales fact snapshot, in its own module ----------------
# ---- and margins & price optimisation (H-12): variable cost rules and price scenarios ----------
from . import analytics_models, assembly_models, pricing_models  # noqa: E402, F401
from .eoq_models import DemandSource as DemandSource  # noqa: E402
from .eoq_models import EoqParameters as EoqParameters  # noqa: E402
from .eoq_models import EoqSettings as EoqSettings  # noqa: E402
from .eoq_models import HoldingMode as HoldingMode  # noqa: E402
from .reorder_models import AlertBasis as AlertBasis  # noqa: E402
from .reorder_models import AlertStatus as AlertStatus  # noqa: E402
from .reorder_models import LowStockAlert as LowStockAlert  # noqa: E402
from .reorder_models import ReorderRule as ReorderRule  # noqa: E402
from .stocktake_models import StockTake as StockTake  # noqa: E402
from .stocktake_models import StockTakeLine as StockTakeLine  # noqa: E402
from .stocktake_models import StockTakeStatus as StockTakeStatus  # noqa: E402
