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

Item (D-01-T02 stub, extended by H-01-T03): what a document line takes from an item.

- ``code`` (unique in the organisation, case-insensitive, among items not archived) and ``name``;
- ``description`` — the line's default description (else the name);
- ``sales_price`` / ``purchase_price`` — default unit prices (4 decimals);
- ``sales_account`` / ``purchase_account`` — default accounts (C-01);
- ``sales_tax_key`` / ``purchase_tax_key`` — default tax codes by key (G-01 code keys, such as
  ``sales.zero_rated`` for basic groceries or ``sales.exempt`` for exempt services). Keys, not
  code versions: the version in force on the document date is resolved per document (G-01-T08),
  and the key is the item step of the place-of-supply precedence (G-02);
- ``is_tracked`` — always False until H-01 adds inventory;
- ``archived_at`` — archived items are hidden from pickers.

``numo9.documents.lines.apply_item`` copies the defaults into a line.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.functions import Coalesce, Concat, Lower, Substr
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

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


class Item(AuditedModel, OrgOwnedModel):
    code = models.CharField(_("code"), max_length=40)
    name = models.CharField(_("name"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    sales_price = models.DecimalField(
        _("sale price"), max_digits=18, decimal_places=4, null=True, blank=True
    )
    purchase_price = models.DecimalField(
        _("purchase price"), max_digits=18, decimal_places=4, null=True, blank=True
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
    sales_tax_key = models.CharField(_("sales tax code"), max_length=60, blank=True)
    purchase_tax_key = models.CharField(_("purchase tax code"), max_length=60, blank=True)
    is_tracked = models.BooleanField(_("track inventory"), default=False)
    archived_at = models.DateTimeField(_("archived"), null=True, blank=True)

    class Meta:
        ordering = ("code",)
        verbose_name = _("item")
        verbose_name_plural = _("items")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("code"),
                condition=models.Q(archived_at__isnull=True),
                name="items_item_code_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(is_tracked=False), name="items_item_untracked_until_h01"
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

    @property
    def is_taxable(self) -> bool:
        """False for an item whose sales code is zero-rated or exempt (no PST warning, G-02)."""
        return self.sales_tax_key not in ("sales.zero_rated", "sales.exempt", "sales.out_of_scope")

    def default_price(self, side: str) -> Decimal | None:
        return self.sales_price if side == "sales" else self.purchase_price
