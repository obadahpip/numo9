"""Permissions of stock (H-03, H-04): see stock; manage locations and stock documents; post and
reverse them (movements post journals); inventory analytics (H-09, H-10); margins and price
scenarios — see, manage, apply to price lists (H-12)."""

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

PRICING_VIEW = register(
    Permission(
        "inventory.pricing.view",
        _("See margins and contribution margin, variable cost rules and price scenarios"),
        "inventory",
        Risk.LOW,
    )
)

PRICING_MANAGE = register(
    Permission(
        "inventory.pricing.manage",
        _("Create, edit, project and discard price scenarios, and manage variable cost rules"),
        "inventory",
        Risk.MEDIUM,
    )
)

PRICING_APPLY = register(
    Permission(
        "inventory.pricing.apply",
        _("Apply price scenarios to price lists (new effective-dated prices)"),
        "inventory",
        Risk.HIGH,
    )
)
