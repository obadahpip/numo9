"""Items in the global search (H-01-T14, A-09): items and item categories.

An **item** is found by its name, description and category (words), its code (exact / prefix,
like an account code) and — exactly — its **SKU and barcode** (``Doc.keys``): typing or scanning
a barcode puts the item first. Archived items stay findable (they are on documents), labelled.
A tracked item needs the Inventory product (``inventory.items.read``: shown locked otherwise);
services and untracked goods are part of Accounting (``accounting.items_basic.read``). A
**category** is found by its name and opens the item list filtered to it.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from numo9.search.registry import Doc, index, register_dependent, register_provider


def item_document(item: Any) -> Doc | None:
    from .categories import full_name
    from .models import ItemType

    org = item.organisation.public_id
    category = full_name(item.category) if item.category_id is not None else ""
    parts = [
        str(item.get_type_display()),
        f"SKU {item.sku}" if item.sku else "",
        category,
        str(_("Archived")) if item.is_archived else "",
    ]
    return Doc(
        title=item.name,
        subtitle=" · ".join(p for p in parts if p),
        code=item.code,
        body=" ".join(x for x in (item.description, category) if x),
        url=f"/o/{org}/inventory/items/{item.public_id}",
        permission_key="inventory.items.view",
        feature_key="inventory.items.read"
        if item.type == ItemType.TRACKED
        else "accounting.items_basic.read",
        keys=tuple(k for k in (item.sku, item.barcode) if k),
    )


def category_document(category: Any) -> Doc | None:
    from .categories import full_name

    org = category.organisation.public_id
    return Doc(
        title=full_name(category),
        subtitle=str(_("Item category")),
        url=f"/o/{org}/inventory/items?category={category.public_id}",
        permission_key="inventory.items.view",
        feature_key="accounting.items_basic.read",
    )


def _category_moved(category: Any) -> None:
    """A renamed or moved category re-indexes its items (their subtitle names it)."""
    from .models import Item

    for item in Item._base_manager.filter(
        category__path__startswith=category.path, deleted_at__isnull=True
    ):
        index(item)
    return None


def register() -> None:
    from .models import Item, ItemCategory

    register_provider(Item, item_document)
    register_provider(ItemCategory, category_document)
    register_dependent(ItemCategory, _category_moved)
