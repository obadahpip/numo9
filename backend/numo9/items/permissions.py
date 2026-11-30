"""Permissions of the items catalog (H-01)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

ITEMS_VIEW = register(
    Permission(
        "inventory.items.view",
        _("See items, categories, suppliers and price lists"),
        "inventory",
        Risk.LOW,
    )
)

ITEMS_MANAGE = register(
    Permission(
        "inventory.items.manage",
        _("Add, edit, import and archive items, categories and price lists"),
        "inventory",
        Risk.MEDIUM,
    )
)
