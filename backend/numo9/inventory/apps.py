from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The product whose activation creates the default location (U-01 product code).
INVENTORY_PRODUCT = "inventory"
#: The record types of the stock locations' audit history (H-03-T14).
LOCATION_AUDIT_TYPES = ("inventory.Location",)


class InventoryConfig(AppConfig):
    """Stock (H-03 onwards): locations and the cached stock level per item × location. The
    items catalog (H-01, H-02) stays in ``numo9.items``; movements (H-04) and costing (H-05)
    build on this app."""

    name = "numo9.inventory"
    label = "inventory"
    verbose_name = _("Inventory")

    def ready(self) -> None:
        from numo9.entitlements.activation import on_activation

        # The first time an organisation is entitled to Inventory it gets the "Main" default
        # location (H-03-T02).
        on_activation(INVENTORY_PRODUCT, _seed_default_location)

        from numo9.audit.query import register_scope

        # The locations' history in the audit viewer: ``?scope=locations`` (H-03-T14).
        register_scope("locations", LOCATION_AUDIT_TYPES)

        from .asof import MovementLedgerProvider
        from .stock import set_as_of_provider

        # The back-dated stock check reads the movement history (H-03-T06).
        set_as_of_provider(MovementLedgerProvider())


def _seed_default_location(organisation: Any) -> None:
    from .locations import seed_default_location

    seed_default_location(organisation)
