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
- ``image`` — a ``files.Document`` (A-06); ``custom_fields`` — a JSON object of values.

``numo9.documents.lines.apply_item`` copies the defaults into a line.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import TYPE_CHECKING, Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.functions import Coalesce, Concat, Lower, Substr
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


class ItemStatus(models.TextChoices):
    ACTIVE = "active", _("Active")
    ARCHIVED = "archived", _("Archived")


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
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"

    def audit_label(self) -> str:
        return str(self)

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

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        if not self.code:
            refuse("code", _("Give the item a code."), "inventory.item.code_required")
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
