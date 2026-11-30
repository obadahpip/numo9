from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The record types of the items catalog's audit history (H-01-T15).
ITEM_AUDIT_TYPES = (
    "items.Item",
    "items.ItemCategory",
    "items.ItemSupplier",
    "items.PriceList",
    "items.PriceListItem",
    "items.ContactPriceList",
    "items.CustomerItemPrice",
    "items.Unit",
    "items.UnitConversion",
)


class ItemsConfig(AppConfig):
    """Items (H-01): products and services picked on document lines. D-01-T02 adds the minimal
    stub the document grid needs; H-01 adds categories, the catalog fields, supplier links,
    price lists, inventory tracking and the item UI."""

    name = "numo9.items"
    label = "items"
    verbose_name = _("Items")

    def ready(self) -> None:
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from .search import register as register_search

        # Items and categories in the global search (H-01-T14).
        register_search()

        from numo9.imports.fields import register_entity
        from numo9.imports.runs import register_runner

        from .importing import ITEM_IMPORT, import_items

        # Item import (H-01-T21) on the B-03 framework.
        register_entity(ITEM_IMPORT)
        register_runner(ITEM_IMPORT.key, import_items)

        from numo9.workspace.saved_views import register_list

        # Saved views of the items list (H-01-T16).
        register_list("inventory.items", _("Items"))

        from numo9.audit.query import register_scope

        # The items catalog's history in the audit viewer: ``?scope=items`` (H-01-T15).
        register_scope("items", ITEM_AUDIT_TYPES)

        # Rows the tenant-isolation sweep makes for the item endpoints (H-01-T10, T11).
        SWEEP_FACTORIES["items.Item"] = _sweep_item
        SWEEP_FACTORIES["items.ItemCategory"] = _sweep_category
        SWEEP_FACTORIES["items.PriceListItem"] = _sweep_price_list_item
        SWEEP_FACTORIES["items.ItemSupplier"] = _sweep_item_supplier
        SWEEP_FACTORIES["items.PriceList"] = _sweep_price_list
        SWEEP_FACTORIES["items.ContactPriceList"] = _sweep_contact_price_list
        SWEEP_FACTORIES["items.CustomerItemPrice"] = _sweep_customer_item_price
        SWEEP_FACTORIES["items.Unit"] = _sweep_unit
        SWEEP_FACTORIES["items.UnitConversion"] = _sweep_unit_conversion

        from numo9.contacts.merge import register_reference

        # A contact merge leaves the supplier links, price-list assignment and customer prices
        # on the merged contact: each has a one-per-item/customer rule a move could break, so
        # the survivor's own records stay as they are and the merge dialog lists these as kept.
        register_reference("items.ItemSupplier", "supplier", "keep", _("item supplier links"))
        register_reference("items.ContactPriceList", "contact", "keep", _("price list assignment"))
        register_reference("items.CustomerItemPrice", "contact", "keep", _("customer prices"))

        from django.db.models.signals import post_save

        from numo9.tenancy.models import Organisation

        # Every new organisation starts with the default units of measure (H-02-T02).
        post_save.connect(
            _seed_new_organisation, sender=Organisation, dispatch_uid="items_seed_units"
        )


def _seed_new_organisation(sender: Any, instance: Any, created: bool, **kwargs: Any) -> None:
    if created and not kwargs.get("raw"):
        from .models import seed_unit_conversions, seed_units

        seed_units(instance)
        seed_unit_conversions(instance)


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


def _sweep_customer(organisation: Any) -> Any:
    import uuid

    from numo9.contacts.models import Contact

    customer = Contact(
        organisation=organisation,
        display_name=f"Sweep customer {uuid.uuid4().hex[:8]}",
        roles=["customer"],
    )
    customer.save()
    return customer


def _sweep_price_list(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import PriceList

    with org_context(organisation):
        price_list = PriceList(organisation=organisation, name=f"Sweep {uuid.uuid4().hex[:8]}")
        price_list.save()
        return price_list


def _sweep_contact_price_list(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import ContactPriceList

    with org_context(organisation):
        row = ContactPriceList(
            organisation=organisation,
            contact=_sweep_customer(organisation),
            price_list=_sweep_price_list(organisation),
        )
        row.save()
        return row


def _sweep_customer_item_price(organisation: Any) -> Any:
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import CustomerItemPrice

    with org_context(organisation):
        row = CustomerItemPrice(
            organisation=organisation,
            contact=_sweep_customer(organisation),
            item=_sweep_item(organisation),
            price=Decimal("1.00"),
        )
        row.save()
        return row


def _sweep_category(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import ItemCategory

    with org_context(organisation):
        category = ItemCategory(organisation=organisation, name=f"Sweep {uuid.uuid4().hex[:8]}")
        category.save()
        return category


def _sweep_price_list_item(organisation: Any) -> Any:
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import PriceListItem

    with org_context(organisation):
        row = PriceListItem(
            organisation=organisation,
            price_list=_sweep_price_list(organisation),
            item=_sweep_item(organisation),
            price=Decimal("1.00"),
        )
        row.save()
        return row


def _sweep_unit(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import Unit

    with org_context(organisation):
        unit = Unit(
            organisation=organisation,
            code=f"sw{uuid.uuid4().hex[:8]}",
            name_i18n={"en-ca": "Sweep"},
        )
        unit.save()
        return unit


def _sweep_unit_conversion(organisation: Any) -> Any:
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import UnitConversion

    with org_context(organisation):
        row = UnitConversion(
            organisation=organisation,
            item=_sweep_item(organisation),
            from_unit=_sweep_unit(organisation),
            to_unit=_sweep_unit(organisation),
            factor=Decimal("2"),
        )
        row.save()
        return row
