"""Permissions of stock (H-03, H-04): see stock; manage locations and stock documents; post and
reverse them (movements post journals)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

STOCK_VIEW = register(
    Permission(
        "inventory.stock.view",
        _("See locations, stock on hand, stock cards, movements, adjustments and transfers"),
        "inventory",
        Risk.LOW,
    )
)

STOCK_MANAGE = register(
    Permission(
        "inventory.stock.manage",
        _("Add and edit locations, and draft stock adjustments and transfers"),
        "inventory",
        Risk.MEDIUM,
    )
)

STOCK_POST = register(
    Permission(
        "inventory.stock.post",
        _("Post and reverse stock adjustments and transfers (they post journals)"),
        "inventory",
        Risk.HIGH,
    )
)

ANALYTICS_VIEW = register(
    Permission(
        "inventory.analytics.view",
        _(
            "See inventory analytics (best sellers, margins, ABC classes, stock movement and "
            "cover), export their lines and refresh them"
        ),
        "inventory",
        Risk.LOW,
    )
)

ANALYTICS_MANAGE = register(
    Permission(
        "inventory.analytics.manage",
        _("Change the inventory analytics settings (ABC and movement class thresholds)"),
        "inventory",
        Risk.MEDIUM,
    )
)
