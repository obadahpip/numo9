from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ItemsConfig(AppConfig):
    """Items (H-01): products and services picked on document lines. D-01-T02 adds the minimal
    stub the document grid needs; H-01 adds categories, the catalog fields, supplier links,
    price lists, inventory tracking and the item UI."""

    name = "numo9.items"
    label = "items"
    verbose_name = _("Items")

    def ready(self) -> None:
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        # Rows the tenant-isolation sweep makes for the item endpoints (H-01-T10, T11).
        SWEEP_FACTORIES["items.Item"] = _sweep_item
        SWEEP_FACTORIES["items.ItemSupplier"] = _sweep_item_supplier


def _sweep_item(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import Item

    with org_context(organisation):
        item = Item(organisation=organisation, code=f"SWEEP-{uuid.uuid4().hex[:8]}", name="Sweep")
        item.save()
        return item


def _sweep_item_supplier(organisation: Any) -> Any:
    import uuid

    from numo9.contacts.models import Contact
    from numo9.tenancy.context import org_context

    from .models import ItemSupplier

    with org_context(organisation):
        supplier = Contact(
            organisation=organisation,
            display_name=f"Sweep supplier {uuid.uuid4().hex[:8]}",
            roles=["supplier"],
        )
        supplier.save()
        link = ItemSupplier(
            organisation=organisation, item=_sweep_item(organisation), supplier=supplier
        )
        link.save()
        return link
