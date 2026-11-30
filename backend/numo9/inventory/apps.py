from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The product whose activation creates the default location (U-01 product code).
INVENTORY_PRODUCT = "inventory"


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


def _seed_default_location(organisation: Any) -> None:
    from .locations import seed_default_location

    seed_default_location(organisation)
