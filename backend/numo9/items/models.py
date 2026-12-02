"""Items catalog (H-01): categories, items, supplier links and price lists.

``ItemCategory`` (H-01-T02) — the organisation's tree of item categories ("Hardware → Fasteners →
Screws"), stored as a **materialised path**: ``path`` is the chain of the ancestors' and the
category's own public ids (``"<hex>/<hex>/"``), so a subtree is one indexed ``path LIKE 'x%'``
query and a cycle can't be represented. ``depth`` runs from 1 (top level) to
``CATEGORY_MAX_DEPTH`` (5), also a database check. Siblings are ordered by ``sort`` then name;
a name is unique among its siblings (case ignored). Moving a category (a new ``parent``) moves
its subtree with it; a move inside itself or deeper than five levels is refused
(``inventory.category.into_itself`` / ``inventory.category.too_deep``).
``numo9.items.categories.ordered_tree`` returns the tree in display order.

``Item`` (D-01-T02 stub, extended by H-01-T03): one product or service of the catalog.

- ``code`` (unique in the organisation, case ignored — archived items keep theirs) and
  ``name``; ``description`` — the line's default description (else the name);
- ``type`` — tracked stock (counted, costed, posts COGS), untracked goods or service (never touch
  stock); ``is_tracked`` mirrors ``type == tracked`` (database check) for the stock hooks;
- ``sku`` (trimmed; unique in the organisation, case ignored) and ``barcode`` (text: leading
  zeros kept, spaces removed; unique in the organisation) — optional, NULL when absent;
- ``category`` — an ``ItemCategory`` of the organisation;
- ``sales_price`` / ``purchase_price`` — the **base sale price** and **base cost** (aliases
  ``base_sale_price`` / ``base_cost``), 4 decimals, never negative;
- ``sales_account`` / ``purchase_account`` / ``inventory_account`` / ``cogs_account`` — default
  accounts (C-01), each fitting its use (``clean``); only tracked stock has an inventory account;
- ``sales_tax_code`` / ``purchase_tax_code`` — the default tax code versions (G-01) picked for the
  item, of the right side; ``sales_tax_key`` / ``purchase_tax_key`` follow them. Resolution uses
  the **key** (``sales.zero_rated`` for basic groceries, ``sales.exempt``…): the version in force on
  the document date applies (G-01-T08), and the key is the item step of the place-of-supply
  precedence (G-02);
- ``is_sold`` / ``is_purchased`` — offered by sales / purchase pickers;
- ``status`` — active or archived; ``archived_at`` is set with it (database check). Archived
  items are hidden from pickers but stay on every document;
- ``image`` — a ``files.Document`` (A-06); ``custom_fields`` — a JSON object of values;
- ``base_unit`` / ``purchase_unit`` / ``sales_unit`` / ``quantity_precision`` (H-02-T04) — the
  unit stock is held in (required for tracked stock; a new item takes "ea"), the default units of
  the purchase and sales grids, and the decimals base quantities are rounded to (4; 0–6).

``numo9.documents.lines.apply_item`` copies the defaults into a line.

``ItemSupplier`` (H-01-T05) — an item's suppliers; one preferred per item.

Price lists (H-01-T06) — ``PriceList`` (name, currency, tax-inclusive, at most one default per
organisation), ``PriceListItem`` (an item's price in a list from a minimum quantity over validity
dates), ``ContactPriceList`` (the one list a customer buys from) and ``CustomerItemPrice`` (a
customer's own price). Prices of the same list (or customer), item and minimum quantity never
overlap in time (model check + PostgreSQL exclusion constraint). Precedence on a document
(H-01-T07): customer price → the contact's list → the default list → the item's base price.

Units of measure (H-02) — ``Unit`` (H-02-T02): the organisation's catalogue of units (each, box,
kg, L…), each with a code (``ea``; never translated, unique in the organisation with case
ignored), a name per language (``name_i18n``, translated) and a dimension (count, mass, volume,
length, time). Every organisation starts with the 14 en-CA defaults (``DEFAULT_UNITS``,
``is_system``); people add their own (pallet, roll…). ``UnitConversion`` (H-02-T03): 1 *from*
= ``factor`` *to*, exact to 6 decimals and above zero, either for one item (1 box = 12 each of
this item) or global (``item`` empty: 1 kg = 1,000 g); the global ones for physical units are
seeded with the units (``DEFAULT_CONVERSIONS``). ``numo9.items.units.UnitConverter`` (H-02-T05)
finds the factor and path between two units (item conversions first) and refuses loops.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import TYPE_CHECKING, Any, ClassVar

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeOperators
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.functions import Coalesce, Concat, Lower, Substr
from django.utils import translation
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

if TYPE_CHECKING:
    from numo9.ledger.models import Account

#: Deepest level of the category tree: a top-level category is depth 1 (H-01-T02).
CATEGORY_MAX_DEPTH = 5
#: One path segment: a public id in hex and a slash.
_SEGMENT = 33


class ItemsError(ValidationError):
    """A refused change to the items catalog: ``{field: [error]}``, each error with a stable code
    (``inventory.…``)."""

    @classmethod
    def on(cls, field: str, message: Any, code: str) -> ItemsError:
        return cls({field: ValidationError(message, code=code)})


class ItemCategory(AuditedModel, OrgOwnedModel):
    """A category of items in the organisation's tree (H-01-T02); see the module docstring."""

    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
        verbose_name=_("parent category"),
    )
    name = models.CharField(_("name"), max_length=80)
    sort = models.PositiveIntegerField(_("sort order"), default=0)
    path = models.CharField(
        _("path"), max_length=_SEGMENT * CATEGORY_MAX_DEPTH, editable=False, default=""
    )
    depth = models.PositiveSmallIntegerField(_("depth"), default=1, editable=False)

    #: Derived from ``parent``: the parent change is the history line, not the path rewrite.
    audit_exclude: ClassVar[frozenset[str]] = frozenset({"path", "depth"})

    class Meta:
        ordering = ("path",)
        verbose_name = _("item category")
        verbose_name_plural = _("item categories")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(depth__gte=1, depth__lte=CATEGORY_MAX_DEPTH),
                name="items_category_max_depth",
            ),
            models.CheckConstraint(condition=~models.Q(name=""), name="items_category_name"),
            models.CheckConstraint(
                condition=models.Q(path__endswith="/"), name="items_category_path_set"
            ),
            models.UniqueConstraint(
                "organisation",
                Coalesce("parent", models.Value(0)),
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="items_category_name_unique",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # Subtree reads are ``path LIKE 'prefix%'``; the path's public ids are unique anyway.
            models.Index(
                fields=("path",), name="items_category_path_idx", opclasses=("varchar_pattern_ops",)
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def segment(self) -> str:
        return f"{self.public_id.hex}/"

    def ancestor_public_ids(self) -> list[str]:
        """The ancestors' public ids (hex), top level first."""
        return [part for part in self.path.split("/") if part][:-1]

    def subtree(self) -> models.QuerySet[ItemCategory]:
        """This category and every category below it."""
        return ItemCategory._base_manager.filter(
            organisation_id=self.organisation_id,
            path__startswith=self.path,
            deleted_at__isnull=True,
        )

    def subtree_height(self) -> int:
        """Levels from this category down to its deepest descendant (a leaf: 1)."""
        deepest = self.subtree().order_by("-depth").values_list("depth", flat=True).first()
        return int(deepest or self.depth) - int(self.depth) + 1

    def clean(self) -> None:
        self.name = " ".join((self.name or "").split())
        if not self.name:
            raise ItemsError.on(
                "name", _("Give the category a name."), "inventory.category.name_required"
            )
        if self.parent_id is None:
            return
        # Read the parent afresh: its path or depth may have changed since it was loaded.
        parent = ItemCategory._base_manager.filter(pk=self.parent_id).first()
        if parent is None:
            raise ItemsError.on(
                "parent",
                _("Choose a category of this organisation."),
                "inventory.category.other_organisation",
            )
        self.parent = parent
        if parent.organisation_id != self.organisation_id or parent.deleted_at is not None:
            raise ItemsError.on(
                "parent",
                _("Choose a category of this organisation."),
                "inventory.category.other_organisation",
            )
        if self.pk is not None and (
            parent.pk == self.pk or parent.path.startswith(self._stored_path() or "\0")
        ):
            raise ItemsError.on(
                "parent",
                _(
                    "%(name)s can't move inside itself or one of its sub-categories. Choose a "
                    "category outside it."
                )
                % {"name": self.name},
                "inventory.category.into_itself",
            )
        height = self.subtree_height() if self.pk is not None else 1
        if parent.depth + height > CATEGORY_MAX_DEPTH:
            raise ItemsError.on(
                "parent",
                _(
                    "Categories can be %(max)d levels deep at most: under %(parent)s, %(name)s "
                    "would reach level %(level)d. Choose a parent closer to the top."
                )
                % {
                    "max": CATEGORY_MAX_DEPTH,
                    "parent": parent.name,
                    "name": self.name,
                    "level": parent.depth + height,
                },
                "inventory.category.too_deep",
            )

    def _stored_path(self) -> str:
        if self.pk is None:
            return ""
        stored = (
            ItemCategory._base_manager.filter(pk=self.pk).values_list("path", flat=True).first()
        )
        return str(stored or "")

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        old_path = self._stored_path()
        parent = self.parent
        self.path = (parent.path if parent is not None else "") + self.segment
        self.depth = (parent.depth if parent is not None else 0) + 1
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "parent" in update_fields:
            kwargs["update_fields"] = [*update_fields, "path", "depth"]
        with transaction.atomic():
            super().save(*args, **kwargs)
            if old_path and old_path != self.path:
                # The subtree moves with the category: one UPDATE rewrites the paths' prefix.
                old_depth = old_path.count("/")
                ItemCategory._base_manager.filter(
                    organisation_id=self.organisation_id, path__startswith=old_path
                ).exclude(pk=self.pk).update(
                    path=Concat(models.Value(self.path), Substr("path", len(old_path) + 1)),
                    depth=models.F("depth") + (self.depth - old_depth),
                )


class ItemType(models.TextChoices):
    """What an item is (H-01): only tracked stock is counted and costed."""

    TRACKED = "tracked", _("Tracked stock")
    UNTRACKED = "untracked", _("Untracked goods")
    SERVICE = "service", _("Service")


class TrackingMode(models.TextChoices):
    """How the units of a tracked item are identified in stock (H-06-T02): quantities only, by
    batch / lot (number, manufacture and expiry dates) or by serial number (one unit each)."""

    NONE = "none", _("None")
    BATCH = "batch", _("Batch / lot")
    SERIAL = "serial", _("Serial number")


class ItemStatus(models.TextChoices):
    ACTIVE = "active", _("Active")
    ARCHIVED = "archived", _("Archived")


#: Decimals of an item's base quantity (H-02): 4 by default, 6 at most (the factors' precision).
DEFAULT_QUANTITY_PRECISION = 4
MAX_QUANTITY_PRECISION = 6
#: The unit a new item is held in when none is given (H-02-T04): "each".
DEFAULT_BASE_UNIT_CODE = "ea"

#: Sales-tax code keys whose sales are not taxable (no PST warning, G-02).
UNTAXED_SALES_KEYS: frozenset[str] = frozenset(
    {"sales.zero_rated", "sales.exempt", "sales.out_of_scope"}
)


class Item(AuditedModel, OrgOwnedModel):
    """A product or service of the organisation's catalog (D-01-T02 stub, H-01-T03 fields)."""

    code = models.CharField(_("code"), max_length=40)
    name = models.CharField(_("name"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    type = models.CharField(
        _("type"),
        max_length=12,
        choices=ItemType.choices,
        default=ItemType.UNTRACKED,
        db_default=ItemType.UNTRACKED,
    )
    # No SKU / no barcode is NULL, not "": the unique indexes then skip items without one.
    sku = models.CharField(_("SKU"), max_length=64, null=True, blank=True)  # noqa: DJ001
    barcode = models.CharField(_("barcode"), max_length=64, null=True, blank=True)  # noqa: DJ001
    category = models.ForeignKey(
        ItemCategory,
        on_delete=models.PROTECT,
        related_name="items",
        null=True,
        blank=True,
        verbose_name=_("category"),
    )
    #: The base sale price (``base_sale_price``) and base cost (``base_cost``): the last step of
    #: the price precedence (H-01-T07). Column names kept from the D-01-T02 stub.
    sales_price = models.DecimalField(
        _("base sale price"), max_digits=18, decimal_places=4, null=True, blank=True
    )
    purchase_price = models.DecimalField(
        _("base cost"), max_digits=18, decimal_places=4, null=True, blank=True
    )
    sales_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("sales account"),
    )
    purchase_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("purchase account"),
    )
    inventory_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("inventory account"),
    )
    cogs_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("cost of goods sold account"),
    )
    #: The tax code version picked as the default (shown by pickers; an expired version is
    #: flagged with its replacement). Resolution uses the code's key (``*_tax_key``), so the
    #: version in force on the document date applies (G-01-T08, G-02).
    sales_tax_code = models.ForeignKey(
        "tax.TaxCode",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("sales tax code"),
    )
    purchase_tax_code = models.ForeignKey(
        "tax.TaxCode",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("purchase tax code"),
    )
    sales_tax_key = models.CharField(_("sales tax code key"), max_length=60, blank=True)
    purchase_tax_key = models.CharField(_("purchase tax code key"), max_length=60, blank=True)
    is_sold = models.BooleanField(_("sold"), default=True, db_default=True)
    is_purchased = models.BooleanField(_("purchased"), default=True, db_default=True)
    #: Mirrors ``type == tracked`` (database check); kept for the stock hooks (E-01-T13).
    is_tracked = models.BooleanField(_("track inventory"), default=False, editable=False)
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=ItemStatus.choices,
        default=ItemStatus.ACTIVE,
        db_default=ItemStatus.ACTIVE,
    )
    archived_at = models.DateTimeField(_("archived"), null=True, blank=True)
    image = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("image"),
    )
    custom_fields = models.JSONField(
        _("custom fields"), default=dict, db_default=models.Value({}, models.JSONField())
    )
    #: Units of measure (H-02-T04): stock is always held in the base unit; the purchase and
    #: sales units are the defaults the document grids pick (else the base unit). A new item
    #: takes the organisation's "ea" (each) when none is given; tracked stock must have one.
    base_unit = models.ForeignKey(
        "items.Unit",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("base unit"),
        help_text=_("The unit stock is held in, e.g. each."),
    )
    purchase_unit = models.ForeignKey(
        "items.Unit",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("purchase unit"),
    )
    sales_unit = models.ForeignKey(
        "items.Unit",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("sales unit"),
    )
    #: Decimals the base quantity is rounded to (H-02 business rule: default 4, at most 6).
    quantity_precision = models.PositiveSmallIntegerField(
        _("quantity precision"),
        default=DEFAULT_QUANTITY_PRECISION,
        db_default=DEFAULT_QUANTITY_PRECISION,
    )
    #: H-03-T04: may a tracked item be issued beyond what is on hand? Empty: the organisation's
    #: default (``OrganisationSettings.inventory_allow_backorder``); see ``backorder_allowed``.
    allow_backorder = models.BooleanField(
        _("allow back-orders"),
        null=True,
        blank=True,
        default=None,
        help_text=_(
            "Issue this item beyond what is on hand (stock goes below zero until it is "
            "received). Empty: the organisation's default."
        ),
    )

    #: H-06-T02: batch / serial tracking of tracked stock; locked once the item has stock
    #: movements (``guards.check_tracking_change``: 409 ``inventory.item.tracking_locked``).
    tracking_mode = models.CharField(
        _("tracking"),
        max_length=8,
        choices=TrackingMode.choices,
        default=TrackingMode.NONE,
        db_default=TrackingMode.NONE,
    )

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"is_tracked"})

    class Meta:
        ordering = ("code",)
        verbose_name = _("item")
        verbose_name_plural = _("items")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            # H-01-T04: code and SKU unique in the organisation with case ignored (archived items
            # keep theirs: they stay on documents); a barcode unique when there is one.
            models.UniqueConstraint("organisation", Lower("code"), name="items_item_code_unique"),
            models.UniqueConstraint("organisation", Lower("sku"), name="items_item_sku_unique"),
            models.UniqueConstraint(
                fields=("organisation", "barcode"),
                condition=models.Q(barcode__isnull=False),
                name="items_item_barcode_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(type__in=ItemType.values), name="items_item_type_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ItemStatus.values), name="items_item_status_valid"
            ),
            # H-06-T02: only tracked stock is batch- or serial-tracked.
            models.CheckConstraint(
                condition=models.Q(tracking_mode=TrackingMode.NONE)
                | models.Q(tracking_mode__in=TrackingMode.values, type=ItemType.TRACKED),
                name="items_item_tracking_mode_valid",
            ),
            models.CheckConstraint(condition=~models.Q(code=""), name="items_item_code_not_blank"),
            models.CheckConstraint(
                condition=models.Q(sku__isnull=True) | ~models.Q(sku=""),
                name="items_item_sku_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(barcode__isnull=True) | ~models.Q(barcode=""),
                name="items_item_barcode_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(is_tracked=True, type=ItemType.TRACKED)
                | (models.Q(is_tracked=False) & ~models.Q(type=ItemType.TRACKED)),
                name="items_item_tracked_matches_type",
            ),
            models.CheckConstraint(
                condition=models.Q(status=ItemStatus.ACTIVE, archived_at__isnull=True)
                | models.Q(status=ItemStatus.ARCHIVED, archived_at__isnull=False),
                name="items_item_status_archived_at",
            ),
            models.CheckConstraint(
                condition=models.Q(sales_tax_key="") | models.Q(sales_tax_key__startswith="sales."),
                name="items_item_sales_tax_key_side",
            ),
            models.CheckConstraint(
                condition=models.Q(purchase_tax_key="")
                | models.Q(purchase_tax_key__startswith="purchase."),
                name="items_item_purchase_tax_key_side",
            ),
            # H-02-T04: tracked stock is held in a base unit; base quantities keep 0–6 decimals.
            models.CheckConstraint(
                condition=models.Q(base_unit__isnull=False) | ~models.Q(type=ItemType.TRACKED),
                name="items_item_tracked_base_unit",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity_precision__lte=MAX_QUANTITY_PRECISION),
                name="items_item_quantity_precision_max",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"

    def audit_label(self) -> str:
        return str(self)

    def audit_action(self, verb: str) -> str:
        """Archiving and reactivating read as their own actions in the audit log (H-01-T15)."""
        return super().audit_action(getattr(self, "_audit_status_verb", None) or verb)

    def _audit_write(
        self, adding: bool, before: dict[str, Any] | None, after: dict[str, Any]
    ) -> None:
        verb = None
        if not adding and before is not None and before.get("status") != after.get("status"):
            verb = "archived" if after.get("status") == ItemStatus.ARCHIVED else "reactivated"
        self._audit_status_verb = verb
        try:
            super()._audit_write(adding, before, after)
        finally:
            self._audit_status_verb = None

    # ---- names of the H-01 card ------------------------------------------------------------

    @property
    def base_sale_price(self) -> Decimal | None:
        return self.sales_price

    @base_sale_price.setter
    def base_sale_price(self, value: Decimal | None) -> None:
        self.sales_price = value

    @property
    def base_cost(self) -> Decimal | None:
        return self.purchase_price

    @base_cost.setter
    def base_cost(self, value: Decimal | None) -> None:
        self.purchase_price = value

    @property
    def is_service(self) -> bool:
        return self.type == ItemType.SERVICE

    @property
    def is_archived(self) -> bool:
        return self.status == ItemStatus.ARCHIVED

    @property
    def is_taxable(self) -> bool:
        """False for an item whose sales code is zero-rated or exempt (no PST warning, G-02)."""
        return self.sales_tax_key not in UNTAXED_SALES_KEYS

    @property
    def backorder_allowed(self) -> bool:
        """The item's own back-order setting, else the organisation's default (H-03-T04)."""
        if self.allow_backorder is not None:
            return bool(self.allow_backorder)
        from numo9.orgsettings.service import get_settings

        return bool(get_settings(self.organisation).inventory_allow_backorder)

    def default_price(self, side: str) -> Decimal | None:
        return self.sales_price if side == "sales" else self.purchase_price

    # ---- archive ---------------------------------------------------------------------------

    def archive(self) -> None:
        """Hide the item from pickers; it stays on every document that used it."""
        if self.status != ItemStatus.ARCHIVED:
            self.status = ItemStatus.ARCHIVED
            self.save()

    def reactivate(self) -> None:
        if self.status != ItemStatus.ACTIVE:
            self.status = ItemStatus.ACTIVE
            self.save()

    # ---- validation and save ---------------------------------------------------------------

    def normalise(self) -> None:
        """Tidy input: code and SKU trimmed, barcode without spaces (leading zeros kept); an
        empty SKU or barcode is no SKU or barcode; ``is_tracked`` and ``archived_at`` follow
        ``type`` and ``status``; tax keys follow the picked tax codes."""
        from django.utils import timezone

        self.code = (self.code or "").strip()
        self.name = " ".join((self.name or "").split())
        self.sku = (self.sku or "").strip() or None
        self.barcode = "".join((self.barcode or "").split()) or None
        self.is_tracked = self.type == ItemType.TRACKED
        if self.status == ItemStatus.ARCHIVED and self.archived_at is None:
            self.archived_at = timezone.now()
        elif self.status == ItemStatus.ACTIVE:
            self.archived_at = None
        if self.sales_tax_code is not None:
            self.sales_tax_key = self.sales_tax_code.code
        if self.purchase_tax_code is not None:
            self.purchase_tax_key = self.purchase_tax_code.code
        if self.custom_fields is None:
            self.custom_fields = {}
        if self.base_unit_id is None and self.pk is None and self.organisation_id is not None:
            self.base_unit = default_base_unit(self.organisation_id)

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        if not self.code:
            refuse("code", _("Give the item a code."), "inventory.item.code_required")
        self._clean_units(refuse)
        if not self.name:
            refuse("name", _("Give the item a name."), "inventory.item.name_required")
        if self.type not in ItemType.values:
            refuse(
                "type",
                _("Choose tracked stock, untracked goods or a service."),
                "inventory.item.type",
            )
        if not isinstance(self.custom_fields, dict):
            refuse(
                "custom_fields",
                _("Custom fields must be a set of named values."),
                "inventory.item.custom_fields",
            )
        for field in ("category", "image"):
            related = getattr(self, field)
            if related is not None and (
                related.organisation_id != self.organisation_id or related.deleted_at is not None
            ):
                refuse(
                    field,
                    _("Choose one of this organisation's records."),
                    f"inventory.item.{field}",
                )
        self._clean_accounts(refuse)
        self._clean_tax_codes(refuse)
        self._clean_unique(refuse)
        from .guards import ItemTypeLocked, check_type_change

        try:
            check_type_change(self, self.type)
        except ItemTypeLocked as locked:
            refuse("type", locked.message, locked.code)
        if self.tracking_mode not in TrackingMode.values:
            refuse(
                "tracking_mode",
                _("Choose no tracking, batch / lot or serial number."),
                "inventory.item.tracking_mode",
            )
        elif self.tracking_mode != TrackingMode.NONE and self.type != ItemType.TRACKED:
            refuse(
                "tracking_mode",
                _("Only tracked stock can be tracked by batch or serial number."),
                "inventory.item.tracking_untracked",
            )
        from .guards import TrackingLocked, check_tracking_change

        try:
            check_tracking_change(self)
        except TrackingLocked as locked:
            refuse("tracking_mode", locked.message, locked.code)
        from .guards import BaseUnitLocked, check_base_unit_change

        try:
            check_base_unit_change(self)
        except BaseUnitLocked as locked:
            refuse("base_unit", locked.message, locked.code)
        for field in ("sales_price", "purchase_price"):
            value = getattr(self, field)
            if value is not None and value < 0:
                refuse(field, _("Enter a price of zero or more."), "inventory.item.negative_price")
        if errors:
            raise ItemsError(errors)

    def _clean_accounts(self, refuse: Any) -> None:
        """Default accounts fit their use (B-01-T06 contexts) and belong to this organisation:
        sales → a sales account; purchases → a purchase account; inventory → an Inventory-type
        asset (tracked stock only); COGS → a cost-of-sales expense."""
        from numo9.ledger.contexts import allowed_in_context
        from numo9.ledger.models import AccountSubtype

        rules: tuple[tuple[str, Callable[[Account], bool], Any], ...] = (
            (
                "sales_account",
                lambda a: allowed_in_context(a, "sales"),
                _(
                    "%(account)s can't be a sales account: choose a revenue or other income "
                    "account."
                ),
            ),
            (
                "purchase_account",
                lambda a: allowed_in_context(a, "purchase"),
                _(
                    "%(account)s can't be a purchase account: choose an expense or an asset "
                    "account."
                ),
            ),
            (
                "inventory_account",
                lambda a: a.subtype == AccountSubtype.INVENTORY and not a.is_archived,
                _("%(account)s can't hold inventory: choose an Inventory-type asset account."),
            ),
            (
                "cogs_account",
                lambda a: a.subtype == AccountSubtype.COST_OF_SALES and not a.is_archived,
                _("%(account)s can't take cost of goods sold: choose a cost-of-sales account."),
            ),
        )
        for field, fits, message in rules:
            account = getattr(self, field)
            if account is None:
                continue
            if account.organisation_id != self.organisation_id or not fits(account):
                refuse(field, message % {"account": str(account)}, f"inventory.item.{field}")
        if self.inventory_account_id is not None and self.type != ItemType.TRACKED:
            refuse(
                "inventory_account",
                _(
                    "Only tracked stock has an inventory account: clear it, or make the item "
                    "tracked."
                ),
                "inventory.item.inventory_account_untracked",
            )

    def _clean_units(self, refuse: Any) -> None:
        """H-02-T04: tracked stock has a base unit; every unit is a live unit of this
        organisation; the precision is 0–6 decimals."""
        if self.type == ItemType.TRACKED and self.base_unit_id is None:
            refuse(
                "base_unit",
                _("Tracked stock needs a base unit: choose the unit you count it in, e.g. each."),
                "inventory.item.base_unit_required",
            )
        for field in ("base_unit", "purchase_unit", "sales_unit"):
            if getattr(self, f"{field}_id") is None:
                continue
            unit = getattr(self, field)
            if unit.organisation_id != self.organisation_id or unit.deleted_at is not None:
                refuse(field, _("Choose a unit of this organisation."), f"inventory.item.{field}")
        precision = self.quantity_precision
        if precision is None or not 0 <= int(precision) <= MAX_QUANTITY_PRECISION:
            refuse(
                "quantity_precision",
                _("Use 0 to %(max)d decimals for quantities.") % {"max": MAX_QUANTITY_PRECISION},
                "inventory.item.quantity_precision",
            )

    def _clean_unique(self, refuse: Any) -> None:
        """Code, SKU (case ignored) and barcode are unique in the organisation (H-01-T04): name
        the item that has it, before the database index refuses it."""
        others = Item._base_manager.filter(organisation_id=self.organisation_id).exclude(pk=self.pk)
        checks = (
            ("code", self.code, {"code__iexact": self.code}),
            ("sku", self.sku, {"sku__iexact": self.sku}),
            ("barcode", self.barcode, {"barcode": self.barcode}),
        )
        labels = {"code": _("code"), "sku": _("SKU"), "barcode": _("barcode")}
        for field, value, lookup in checks:
            if not value:
                continue
            other = others.filter(**lookup).first()
            if other is not None:
                refuse(
                    field,
                    _(
                        "%(other)s already uses the %(field)s %(value)s. Enter another %(field)s, "
                        "or edit that item."
                    )
                    % {"other": str(other), "field": labels[field], "value": value},
                    f"inventory.item.{field}_taken",
                )

    def _clean_tax_codes(self, refuse: Any) -> None:
        for side in ("sales", "purchase"):
            code = getattr(self, f"{side}_tax_code")
            if code is None:
                continue
            if (
                code.organisation_id != self.organisation_id
                or code.side != side
                or not (code.code.startswith(f"{side}."))
            ):
                refuse(
                    f"{side}_tax_code",
                    _("%(code)s can't be the item's %(side)s tax code: choose a %(side)s code.")
                    % {"code": code.code, "side": _("sales") if side == "sales" else _("purchase")},
                    f"inventory.item.{side}_tax_code",
                )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.normalise()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            derived = {"is_tracked", "archived_at", "sales_tax_key", "purchase_tax_key"}
            kwargs["update_fields"] = list({*update_fields, *derived})
        self.clean()
        super().save(*args, **kwargs)


def default_base_unit(organisation_id: Any) -> Unit | None:
    """The organisation's live "ea" unit (each), the base unit of a new item (H-02-T04)."""
    return (
        Unit._base_manager.filter(
            organisation_id=organisation_id,
            code__iexact=DEFAULT_BASE_UNIT_CODE,
            deleted_at__isnull=True,
        )
        .order_by("pk")
        .first()
    )


class ItemSupplier(AuditedModel, OrgOwnedModel):
    """A supplier of an item (H-01-T05): the supplier's own SKU, the last cost paid and its
    currency, lead time and minimum order. One supplier once per item; **one preferred supplier
    per item** (partial unique index): reorder suggestions (H-07, H-11) group by it.

    The currency defaults to the supplier's (R-01); the supplier must be a contact of the
    organisation with the supplier role. A contact linked to items can't be deleted (PROTECT):
    archive it instead.
    """

    item = models.ForeignKey(
        Item, on_delete=models.CASCADE, related_name="supplier_links", verbose_name=_("item")
    )
    supplier = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        related_name="item_links",
        verbose_name=_("supplier"),
    )
    supplier_sku = models.CharField(_("supplier SKU"), max_length=64, blank=True)
    last_cost = models.DecimalField(
        _("last cost"), max_digits=18, decimal_places=4, null=True, blank=True
    )
    currency = models.CharField(_("currency"), max_length=3, blank=True)
    lead_time_days = models.PositiveIntegerField(_("lead time (days)"), null=True, blank=True)
    min_order_qty = models.DecimalField(
        _("minimum order quantity"), max_digits=18, decimal_places=4, null=True, blank=True
    )
    preferred = models.BooleanField(_("preferred supplier"), default=False)

    class Meta:
        ordering = ("-preferred", "pk")
        verbose_name = _("item supplier")
        verbose_name_plural = _("item suppliers")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("item", "supplier"),
                condition=models.Q(deleted_at__isnull=True),
                name="items_supplier_once_per_item",
            ),
            models.UniqueConstraint(
                fields=("item",),
                condition=models.Q(preferred=True, deleted_at__isnull=True),
                name="items_supplier_one_preferred",
            ),
            models.CheckConstraint(
                condition=models.Q(currency__regex=r"^[A-Z]{3}$"),
                name="items_supplier_currency_format",
            ),
            models.CheckConstraint(
                condition=models.Q(last_cost__isnull=True) | models.Q(last_cost__gte=0),
                name="items_supplier_last_cost_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(min_order_qty__isnull=True) | models.Q(min_order_qty__gt=0),
                name="items_supplier_min_order_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item} ← {self.supplier}"

    @property
    def item_public_id(self) -> Any:
        """The item's public id: the route of the item's suppliers (H-01-T11)."""
        return self.item.public_id

    def normalise(self) -> None:
        from numo9.contacts.validators import normalise_currency

        self.supplier_sku = (self.supplier_sku or "").strip()
        currency = normalise_currency(self.currency or "")
        if not currency and self.supplier_id is not None:
            currency = self.supplier.currency
        self.currency = currency or ""

    def clean(self) -> None:
        from numo9.contacts.validators import validate_currency

        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        if self.item_id is not None and self.item.organisation_id != self.organisation_id:
            refuse("item", _("Choose an item of this organisation."), "inventory.supplier.item")
        supplier = self.supplier if self.supplier_id is not None else None
        if supplier is not None and (
            supplier.organisation_id != self.organisation_id or not supplier.is_supplier
        ):
            refuse(
                "supplier",
                _("%(name)s isn't a supplier of this organisation: add the supplier role first.")
                % {"name": supplier.display_name},
                "inventory.supplier.not_supplier",
            )
        try:
            validate_currency(self.currency)
        except ValidationError:
            refuse(
                "currency",
                _("Use a three-letter currency code such as CAD or USD."),
                "inventory.supplier.currency",
            )
        if self.preferred and self.item_id is not None:
            other = (
                ItemSupplier._base_manager.filter(
                    item_id=self.item_id, preferred=True, deleted_at__isnull=True
                )
                .exclude(pk=self.pk)
                .select_related("supplier")
                .first()
            )
            if other is not None:
                refuse(
                    "preferred",
                    _(
                        "%(item)s already has a preferred supplier (%(supplier)s). Make this one "
                        "preferred instead, or leave it as another supplier."
                    )
                    % {"item": self.item.code, "supplier": other.supplier.display_name},
                    "inventory.supplier.preferred_taken",
                )
        if errors:
            raise ItemsError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.normalise()
        self.clean()
        super().save(*args, **kwargs)

    @transaction.atomic
    def make_preferred(self) -> None:
        """Make this supplier the item's preferred one (the previous one stops being it)."""
        for other in ItemSupplier._base_manager.filter(
            item_id=self.item_id, preferred=True, deleted_at__isnull=True
        ).exclude(pk=self.pk):
            other.preferred = False
            other.save(update_fields=["preferred", "updated_at"])
        if not self.preferred:
            self.preferred = True
            self.save(update_fields=["preferred", "updated_at"])


# ---- price lists (H-01-T06) ----------------------------------------------------------------------


def _date_label(day: Any, open_label: Any) -> str:
    return f"{day.day} {day.strftime('%b %Y')}" if day is not None else str(open_label)


class PriceList(AuditedModel, OrgOwnedModel):
    """A named list of item prices (H-01-T06): Base, Wholesale, Retail… in one currency, with
    prices that include tax or not. At most one list per organisation is the **default** (the
    precedence step after the contact's own list, H-01-T07). Names are unique, case ignored."""

    name = models.CharField(_("name"), max_length=80)
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    tax_inclusive = models.BooleanField(_("prices include tax"), default=False)
    is_default = models.BooleanField(_("default price list"), default=False)

    class Meta:
        ordering = ("-is_default", "name")
        verbose_name = _("price list")
        verbose_name_plural = _("price lists")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="items_pricelist_name_unique",
            ),
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(is_default=True, deleted_at__isnull=True),
                name="items_pricelist_one_default",
            ),
            models.CheckConstraint(
                condition=models.Q(currency__regex=r"^[A-Z]{3}$"),
                name="items_pricelist_currency_format",
            ),
            models.CheckConstraint(condition=~models.Q(name=""), name="items_pricelist_name"),
        ]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        from numo9.contacts.validators import normalise_currency, validate_currency

        self.name = " ".join((self.name or "").split())
        self.currency = normalise_currency(self.currency)
        errors: dict[str, list[ValidationError]] = {}
        if not self.name:
            errors["name"] = [
                ValidationError(_("Give the price list a name."), code="inventory.pricelist.name")
            ]
        try:
            validate_currency(self.currency)
        except ValidationError:
            errors["currency"] = [
                ValidationError(
                    _("Use a three-letter currency code such as CAD or USD."),
                    code="inventory.pricelist.currency",
                )
            ]
        if self.is_default and self.deleted_at is None:
            other = (
                PriceList._base_manager.filter(
                    organisation_id=self.organisation_id, is_default=True, deleted_at__isnull=True
                )
                .exclude(pk=self.pk)
                .first()
            )
            if other is not None:
                errors["is_default"] = [
                    ValidationError(
                        _(
                            "%(name)s is already the default price list. Make this list the "
                            "default instead, or leave it as another list."
                        )
                        % {"name": other.name},
                        code="inventory.pricelist.default_taken",
                    )
                ]
        if errors:
            raise ItemsError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        super().save(*args, **kwargs)

    @transaction.atomic
    def make_default(self) -> None:
        """Make this list the organisation's default (the previous default stops being it)."""
        for other in PriceList._base_manager.filter(
            organisation_id=self.organisation_id, is_default=True, deleted_at__isnull=True
        ).exclude(pk=self.pk):
            other.is_default = False
            other.save(update_fields=["is_default", "updated_at"])
        if not self.is_default:
            self.is_default = True
            self.save(update_fields=["is_default", "updated_at"])


class EffectivePrice(AuditedModel, OrgOwnedModel):
    """A price from a minimum quantity over a period (``valid_from`` … ``valid_to``, both
    inclusive, null = open): the base of ``PriceListItem`` and ``CustomerItemPrice``. Prices of
    the same owner, item and minimum quantity never overlap in time — refused by ``clean`` with
    a message naming the existing price, and by a PostgreSQL exclusion constraint."""

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="+")
    price = models.DecimalField(_("price"), max_digits=18, decimal_places=4)
    min_qty = models.DecimalField(
        _("minimum quantity"), max_digits=18, decimal_places=4, default=Decimal("1")
    )
    valid_from = models.DateField(_("valid from"), null=True, blank=True)
    valid_to = models.DateField(_("valid to"), null=True, blank=True)

    #: The field naming the owner of the price (the price list or the customer).
    owner_field: ClassVar[str] = ""

    class Meta:
        abstract = True

    def owner_label(self) -> str:
        return str(getattr(self, self.owner_field))

    def _overlapping(self) -> Any:
        others = (
            type(self)
            ._base_manager.filter(
                **{
                    self.owner_field: getattr(self, f"{self.owner_field}_id"),
                    "item_id": self.item_id,
                    "min_qty": self.min_qty,
                    "deleted_at__isnull": True,
                }
            )
            .exclude(pk=self.pk)
        )
        if self.valid_to is not None:
            others = others.filter(
                models.Q(valid_from__isnull=True) | models.Q(valid_from__lte=self.valid_to)
            )
        if self.valid_from is not None:
            others = others.filter(
                models.Q(valid_to__isnull=True) | models.Q(valid_to__gte=self.valid_from)
            )
        return others.order_by("valid_from").first()

    def clean_price(self, errors: dict[str, list[ValidationError]]) -> None:
        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        if self.item_id is not None and self.item.organisation_id != self.organisation_id:
            refuse("item", _("Choose an item of this organisation."), "inventory.price.item")
        if self.price is not None and self.price < 0:
            refuse("price", _("Enter a price of zero or more."), "inventory.price.negative")
        if self.min_qty is None or self.min_qty <= 0:
            refuse(
                "min_qty",
                _("Enter a minimum quantity above zero (1 for every quantity)."),
                "inventory.price.min_qty",
            )
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            refuse(
                "valid_to",
                _("The price can't end before it starts: choose an end date on or after %(start)s.")
                % {"start": _date_label(self.valid_from, "")},
                "inventory.price.range",
            )
        if errors or self.item_id is None:
            return
        other = self._overlapping()
        if other is not None:
            refuse(
                "valid_from",
                _(
                    "%(owner)s already has a price for %(item)s from a quantity of %(qty)s, valid "
                    "%(start)s to %(end)s. Change the dates so they don't overlap, or edit that "
                    "price."
                )
                % {
                    "owner": self.owner_label(),
                    "item": self.item.code,
                    "qty": f"{other.min_qty.normalize():f}",
                    "start": _date_label(other.valid_from, _("from the start")),
                    "end": _date_label(other.valid_to, _("with no end date")),
                },
                "inventory.price.overlap",
            )


def _no_overlap(owner: str, name: str) -> ExclusionConstraint:
    from numo9.tax.models import DateRange

    return ExclusionConstraint(
        name=name,
        index_type="GIST",
        expressions=[
            (owner, RangeOperators.EQUAL),
            ("item", RangeOperators.EQUAL),
            ("min_qty", RangeOperators.EQUAL),
            (
                DateRange("valid_from", "valid_to", models.Value("[]")),
                RangeOperators.OVERLAPS,
            ),
        ],
        condition=models.Q(deleted_at__isnull=True),
        violation_error_code="inventory.price.overlap",
        violation_error_message=_("Another price for this item and quantity overlaps these dates."),
    )


def _price_checks(prefix: str) -> list[models.BaseConstraint]:
    return [
        models.CheckConstraint(condition=models.Q(price__gte=0), name=f"{prefix}_price_positive"),
        models.CheckConstraint(
            condition=models.Q(min_qty__gt=0), name=f"{prefix}_min_qty_positive"
        ),
        models.CheckConstraint(
            condition=models.Q(valid_from__isnull=True)
            | models.Q(valid_to__isnull=True)
            | models.Q(valid_to__gte=models.F("valid_from")),
            name=f"{prefix}_range_valid",
        ),
    ]


class PriceListItem(EffectivePrice):
    """An item's price in a price list (H-01-T06), from ``min_qty`` (quantity breaks) and over
    its validity dates, in the list's currency."""

    price_list = models.ForeignKey(
        PriceList, on_delete=models.CASCADE, related_name="entries", verbose_name=_("price list")
    )
    item = models.ForeignKey(
        Item, on_delete=models.CASCADE, related_name="price_list_entries", verbose_name=_("item")
    )

    owner_field = "price_list"

    class Meta:
        ordering = ("price_list", "item", "min_qty", "valid_from")
        verbose_name = _("price list item")
        verbose_name_plural = _("price list items")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            *_price_checks("items_pricelistitem"),
            # PostgreSQL only (btree_gist): added by PostgresOnlyAddConstraint in the migration.
            _no_overlap("price_list", "items_pricelistitem_no_overlap"),
        ]

    def __str__(self) -> str:
        return f"{self.price_list} · {self.item.code} ≥ {self.min_qty}"

    @property
    def price_list_public_id(self) -> Any:
        """The list's public id: the route of the list's prices (H-01-T11)."""
        return self.price_list.public_id

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        if self.price_list_id is not None and self.price_list.organisation_id != (
            self.organisation_id
        ):
            errors["price_list"] = [
                ValidationError(
                    _("Choose a price list of this organisation."), code="inventory.price.list"
                )
            ]
        self.clean_price(errors)
        if errors:
            raise ItemsError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        super().save(*args, **kwargs)


class ContactPriceList(AuditedModel, OrgOwnedModel):
    """The price list a customer buys from (H-01-T06): at most one per contact. A list in
    another currency than the contact's is allowed (R-01 converts on the document date)."""

    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        related_name="price_list_assignments",
        verbose_name=_("contact"),
    )
    price_list = models.ForeignKey(
        PriceList,
        on_delete=models.PROTECT,
        related_name="contact_assignments",
        verbose_name=_("price list"),
    )

    class Meta:
        verbose_name = _("contact price list")
        verbose_name_plural = _("contact price lists")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("contact",),
                condition=models.Q(deleted_at__isnull=True),
                name="items_contactpricelist_one_per_contact",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.contact} → {self.price_list}"

    @property
    def contact_public_id(self) -> Any:
        return self.contact.public_id

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        _clean_customer(self, errors)
        if self.price_list_id is not None and (
            self.price_list.organisation_id != self.organisation_id
            or self.price_list.deleted_at is not None
        ):
            errors["price_list"] = [
                ValidationError(
                    _("Choose a price list of this organisation."), code="inventory.price.list"
                )
            ]
        if errors:
            raise ItemsError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        super().save(*args, **kwargs)


def _clean_customer(record: Any, errors: dict[str, list[ValidationError]]) -> None:
    contact = record.contact if record.contact_id is not None else None
    if contact is not None and (
        contact.organisation_id != record.organisation_id or not contact.is_customer
    ):
        errors["contact"] = [
            ValidationError(
                _("%(name)s isn't a customer of this organisation: add the customer role first.")
                % {"name": contact.display_name},
                code="inventory.price.not_customer",
            )
        ]


class CustomerItemPrice(EffectivePrice):
    """A customer-specific price of an item (H-01-T06): the first step of the precedence
    (H-01-T07), in the given currency (the customer's by default), from ``min_qty`` and over
    its validity dates."""

    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        related_name="item_prices",
        verbose_name=_("customer"),
    )
    item = models.ForeignKey(
        Item, on_delete=models.CASCADE, related_name="customer_prices", verbose_name=_("item")
    )
    currency = models.CharField(_("currency"), max_length=3, blank=True)

    owner_field = "contact"

    class Meta:
        ordering = ("contact", "item", "min_qty", "valid_from")
        verbose_name = _("customer item price")
        verbose_name_plural = _("customer item prices")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            *_price_checks("items_customerprice"),
            models.CheckConstraint(
                condition=models.Q(currency__regex=r"^[A-Z]{3}$"),
                name="items_customerprice_currency_format",
            ),
            # PostgreSQL only (btree_gist): added by PostgresOnlyAddConstraint in the migration.
            _no_overlap("contact", "items_customerprice_no_overlap"),
        ]

    def __str__(self) -> str:
        return f"{self.contact} · {self.item.code} ≥ {self.min_qty}"

    @property
    def contact_public_id(self) -> Any:
        """The customer's public id: the route of the customer's prices (H-01-T11)."""
        return self.contact.public_id

    def owner_label(self) -> str:
        return str(self.contact.display_name)

    def clean(self) -> None:
        from numo9.contacts.validators import normalise_currency, validate_currency

        errors: dict[str, list[ValidationError]] = {}
        currency = normalise_currency(self.currency or "")
        if not currency and self.contact_id is not None:
            currency = self.contact.currency
        self.currency = currency
        try:
            validate_currency(self.currency)
        except ValidationError:
            errors["currency"] = [
                ValidationError(
                    _("Use a three-letter currency code such as CAD or USD."),
                    code="inventory.price.currency",
                )
            ]
        _clean_customer(self, errors)
        self.clean_price(errors)
        if errors:
            raise ItemsError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        super().save(*args, **kwargs)


# ---- units of measure (H-02) ---------------------------------------------------------------------

#: The language a unit's name is entered in first (as for payment terms and accounts).
UNIT_SOURCE_LANGUAGE = "en-ca"
#: A unit code: a letter, then letters, digits, ".", "_" or "-"; no spaces (the quantity parser
#: reads "2 box" and "2bx", H-02-T06), at most 16 characters.
UNIT_CODE_PATTERN = r"^[A-Za-z][A-Za-z0-9._-]{0,15}$"


class UnitDimension(models.TextChoices):
    """What a unit measures: conversions only make sense inside one dimension, except item
    conversions between count and another dimension (1 bag = 25 kg of this item)."""

    COUNT = "count", _("Count")
    MASS = "mass", _("Mass")
    VOLUME = "volume", _("Volume")
    LENGTH = "length", _("Length")
    TIME = "time", _("Time")


#: The units every new organisation starts with (en-CA): (code, English name, dimension).
#: French names arrive with Phase 6 (H-02-T14 makes the names translatable, codes are not).
DEFAULT_UNITS: tuple[tuple[str, str, str], ...] = (
    ("ea", "Each", UnitDimension.COUNT),
    ("box", "Box", UnitDimension.COUNT),
    ("case", "Case", UnitDimension.COUNT),
    ("dz", "Dozen", UnitDimension.COUNT),
    ("pk", "Pack", UnitDimension.COUNT),
    ("pr", "Pair", UnitDimension.COUNT),
    ("kg", "Kilogram", UnitDimension.MASS),
    ("g", "Gram", UnitDimension.MASS),
    ("L", "Litre", UnitDimension.VOLUME),
    ("mL", "Millilitre", UnitDimension.VOLUME),
    ("m", "Metre", UnitDimension.LENGTH),
    ("cm", "Centimetre", UnitDimension.LENGTH),
    ("h", "Hour", UnitDimension.TIME),
    ("min", "Minute", UnitDimension.TIME),
)


class Unit(AuditedModel, OrgOwnedModel):
    """A unit of measure of the organisation (H-02-T02); see the module docstring.

    - ``code`` — what lines show and the quantity parser reads (``box``); unique in the
      organisation with case ignored among live units; a system unit's code can't change;
    - ``name_i18n`` — the name per language (``{"en-ca": "Box"}``), required in English;
    - ``dimension`` — count, mass, volume, length or time;
    - ``is_system`` — one of the seeded defaults (``DEFAULT_UNITS``), set by the seed only;
    - ``position`` — order inside its dimension (the seed's order, then added units).

    A unit is soft-deleted (``deleted_at``); deleting one in use is refused by H-02-T09.
    """

    code = models.CharField(_("code"), max_length=16)
    name_i18n = models.JSONField(
        _("name"), default=dict, help_text=_('The name per language, e.g. {"en-ca": "Box"}.')
    )
    dimension = models.CharField(
        _("dimension"), max_length=8, choices=UnitDimension.choices, default=UnitDimension.COUNT
    )
    is_system = models.BooleanField(_("default unit"), default=False, editable=False)
    position = models.PositiveSmallIntegerField(_("position"), default=0)

    class Meta:
        ordering = ("dimension", "position", "code")
        verbose_name = _("unit of measure")
        verbose_name_plural = _("units of measure")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("code"),
                condition=models.Q(deleted_at__isnull=True),
                name="items_unit_code_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(code__regex=UNIT_CODE_PATTERN), name="items_unit_code_format"
            ),
            models.CheckConstraint(
                condition=models.Q(dimension__in=UnitDimension.values),
                name="items_unit_dimension_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.code

    def audit_label(self) -> str:
        return f"{self.code} — {self.name}"

    @property
    def name(self) -> str:
        return self.name_in(translation.get_language() or UNIT_SOURCE_LANGUAGE)

    def name_in(self, language: str) -> str:
        names = self.name_i18n or {}
        return str(names.get(language.lower()) or names.get(UNIT_SOURCE_LANGUAGE) or self.code)

    def normalise(self) -> None:
        self.code = (self.code or "").strip()
        names = {k: " ".join(str(v).split()) for k, v in (self.name_i18n or {}).items() if v}
        self.name_i18n = {str(k).lower(): v for k, v in names.items() if v}

    def clean(self) -> None:
        import re

        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        if not re.match(UNIT_CODE_PATTERN, self.code):
            refuse(
                "code",
                _(
                    "Use a short code without spaces that starts with a letter, e.g. box or kg "
                    "(16 characters at most)."
                ),
                "inventory.unit.code",
            )
        else:
            taken = (
                Unit._base_manager.filter(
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
                    _("The code %(code)s is already used by the unit %(name)s.")
                    % {"code": self.code, "name": taken.name},
                    "inventory.unit.code_taken",
                )
        if self.pk is not None and self.is_system:
            before = Unit._base_manager.filter(pk=self.pk).values_list("code", flat=True).first()
            if before is not None and before != self.code:
                refuse(
                    "code",
                    _(
                        "%(code)s is one of the default units: its code can't change. Rename it, "
                        "or add a unit with the new code."
                    )
                    % {"code": before},
                    "inventory.unit.system_code",
                )
        if not self.name_i18n.get(UNIT_SOURCE_LANGUAGE):
            refuse("name_i18n", _("Enter the English name."), "inventory.unit.name_required")
        if self.dimension not in UnitDimension.values:
            refuse(
                "dimension",
                _("Choose what the unit measures: count, mass, volume, length or time."),
                "inventory.unit.dimension",
            )
        if errors:
            raise ItemsError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.normalise()
        update_fields = kwargs.get("update_fields")
        if update_fields is None or set(update_fields) - {"updated_at", "deleted_at", "position"}:
            self.clean()
        super().save(*args, **kwargs)


def seed_units(organisation: Any, model: Any = None) -> int:
    """Create the default units an organisation lacks (by code, case ignored); returns how many
    were made. One bulk insert by the platform, no audit event per row (like the payment terms):
    part of creating the organisation, not someone's change. ``model`` lets a data migration
    pass its historical model."""
    model = model or Unit
    existing = {
        code.lower()
        for code in model._base_manager.filter(
            organisation_id=organisation.pk, deleted_at__isnull=True
        ).values_list("code", flat=True)
    }
    rows = [
        model(
            organisation_id=organisation.pk,
            code=code,
            name_i18n={UNIT_SOURCE_LANGUAGE: name},
            dimension=dimension,
            is_system=True,
            position=position,
        )
        for position, (code, name, dimension) in enumerate(DEFAULT_UNITS)
        if code.lower() not in existing
    ]
    model._base_manager.bulk_create(rows, ignore_conflicts=True)
    return len(rows)


#: Global conversions every new organisation starts with: 1 *from* = factor *to*.
DEFAULT_CONVERSIONS: tuple[tuple[str, str, str], ...] = (
    ("dz", "ea", "12"),
    ("kg", "g", "1000"),
    ("L", "mL", "1000"),
    ("m", "cm", "100"),
    ("h", "min", "60"),
)
#: Factor precision: Decimal(18, 6) — at most 12 digits before the point.
CONVERSION_FACTOR_DIGITS = 18
CONVERSION_FACTOR_PLACES = 6


class UnitConversion(AuditedModel, OrgOwnedModel):
    """1 ``from_unit`` = ``factor`` ``to_unit`` (H-02-T03): for one ``item`` (1 box = 12 each of
    this chair; may cross dimensions — 1 bag = 25 kg) or global when ``item`` is empty (1 kg =
    1,000 g; inside one dimension). The factor is exact (6 decimals) and above zero — model and
    database check. The two units differ, belong to the organisation, and a pair is defined once
    per item (or once globally) among live conversions. The converter (H-02-T05) tries the item's
    conversions before the global ones, follows chains both ways and refuses cycles.
    """

    item = models.ForeignKey(
        Item,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="unit_conversions",
        verbose_name=_("item"),
        help_text=_("Empty for a conversion that applies to every item (1 kg = 1,000 g)."),
    )
    from_unit = models.ForeignKey(
        Unit, on_delete=models.PROTECT, related_name="+", verbose_name=_("from unit")
    )
    to_unit = models.ForeignKey(
        Unit, on_delete=models.PROTECT, related_name="+", verbose_name=_("to unit")
    )
    factor = models.DecimalField(
        _("factor"),
        max_digits=CONVERSION_FACTOR_DIGITS,
        decimal_places=CONVERSION_FACTOR_PLACES,
        help_text=_("How many to-units one from-unit holds, e.g. 12 for 1 box = 12 each."),
    )

    class Meta:
        ordering = ("item_id", "from_unit_id", "to_unit_id")
        verbose_name = _("unit conversion")
        verbose_name_plural = _("unit conversions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(factor__gt=0), name="items_unitconversion_factor_positive"
            ),
            models.CheckConstraint(
                condition=~models.Q(from_unit=models.F("to_unit")),
                name="items_unitconversion_two_units",
            ),
            models.UniqueConstraint(
                "organisation",
                Coalesce("item", models.Value(0)),
                "from_unit",
                "to_unit",
                condition=models.Q(deleted_at__isnull=True),
                name="items_unitconversion_once",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "item"), name="items_unitconversion_item_idx"),
        ]

    def __str__(self) -> str:
        factor = f"{Decimal(self.factor).normalize():f}" if self.factor is not None else "?"
        return f"1 {self.from_unit} = {factor} {self.to_unit}"

    def audit_label(self) -> str:
        scope = self.item.code if self.item is not None else _("all items")
        return f"{self} ({scope})"

    def clean(self) -> None:
        from decimal import InvalidOperation

        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        try:
            factor = Decimal(self.factor) if self.factor is not None else None
        except (InvalidOperation, TypeError, ValueError):
            factor = None
        if factor is not None and factor.is_finite():
            self.factor = factor
        if factor is None or not factor.is_finite() or factor <= 0:
            refuse(
                "factor", _("Enter a factor above zero, e.g. 12."), "inventory.conversion.factor"
            )
        elif factor != factor.quantize(Decimal(1).scaleb(-CONVERSION_FACTOR_PLACES)) or (
            factor.adjusted() >= CONVERSION_FACTOR_DIGITS - CONVERSION_FACTOR_PLACES
        ):
            refuse(
                "factor",
                _("Use at most 6 decimals and 12 digits before the point, e.g. 0.083333."),
                "inventory.conversion.factor_precision",
            )
        item = self.item if self.item_id is not None else None
        if item is not None and item.organisation_id != self.organisation_id:
            refuse("item", _("Choose an item of this organisation."), "inventory.conversion.item")
        units = {}
        for field in ("from_unit", "to_unit"):
            if getattr(self, f"{field}_id") is None:
                continue
            unit = getattr(self, field)
            if unit.organisation_id != self.organisation_id or unit.deleted_at is not None:
                refuse(field, _("Choose a unit of this organisation."), "inventory.conversion.unit")
            else:
                units[field] = unit
        if len(units) == 2:
            source, target = units["from_unit"], units["to_unit"]
            if source.pk == target.pk:
                refuse(
                    "to_unit",
                    _("Choose two different units: 1 %(code)s is always 1 %(code)s.")
                    % {"code": source.code},
                    "inventory.conversion.same_unit",
                )
            elif self.item_id is None and source.dimension != target.dimension:
                refuse(
                    "to_unit",
                    _(
                        "%(from)s and %(to)s measure different things, so a conversion for every "
                        "item can't link them. Add it under the item instead (for example 1 bag "
                        "= 25 kg)."
                    )
                    % {"from": source.code, "to": target.code},
                    "inventory.conversion.dimension",
                )
            else:
                taken = UnitConversion._base_manager.filter(
                    organisation_id=self.organisation_id,
                    item__isnull=self.item_id is None,
                    from_unit_id=source.pk,
                    to_unit_id=target.pk,
                    deleted_at__isnull=True,
                ).exclude(pk=self.pk)
                if self.item_id is not None:
                    taken = taken.filter(item_id=self.item_id)
                if taken.exists():
                    refuse(
                        "to_unit",
                        _(
                            "A conversion from %(from)s to %(to)s already exists here: change "
                            "its factor instead."
                        )
                        % {"from": source.code, "to": target.code},
                        "inventory.conversion.exists",
                    )
        if not errors and len(units) == 2:
            # H-02-T05: a conversion that closes a loop with a different factor is refused.
            from .units import ConversionLoop, check_loops

            try:
                check_loops(self)
            except ConversionLoop as loop:
                refuse("factor", loop.message, loop.code)
        if errors:
            raise ItemsError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        update_fields = kwargs.get("update_fields")
        if update_fields is None or set(update_fields) - {"updated_at", "deleted_at"}:
            self.clean()
        super().save(*args, **kwargs)


def seed_unit_conversions(
    organisation: Any, unit_model: Any = None, conversion_model: Any = None
) -> int:
    """Create the default global conversions an organisation lacks (``DEFAULT_CONVERSIONS``,
    between its live units with those codes); returns how many were made. Platform bulk insert
    like ``seed_units``; a pair the organisation already defines (or whose unit it removed) is
    skipped."""
    unit_model = unit_model or Unit
    conversion_model = conversion_model or UnitConversion
    units = dict(
        unit_model._base_manager.filter(
            organisation_id=organisation.pk, deleted_at__isnull=True, is_system=True
        ).values_list("code", "pk")
    )
    existing = set(
        conversion_model._base_manager.filter(
            organisation_id=organisation.pk, item__isnull=True, deleted_at__isnull=True
        ).values_list("from_unit_id", "to_unit_id")
    )
    rows = [
        conversion_model(
            organisation_id=organisation.pk,
            item=None,
            from_unit_id=units[source],
            to_unit_id=units[target],
            factor=Decimal(factor),
        )
        for source, target, factor in DEFAULT_CONVERSIONS
        if source in units
        and target in units
        and (units[source], units[target]) not in existing
        and (units[target], units[source]) not in existing
    ]
    conversion_model._base_manager.bulk_create(rows, ignore_conflicts=True)
    return len(rows)
