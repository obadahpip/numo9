"""Permissions of multi-currency (R-01)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

CURRENCIES_VIEW = register(
    Permission(
        "accounting.currencies.view",
        _("See the organisation's currencies and exchange rates"),
        "accounting",
        Risk.LOW,
    )
)

CURRENCIES_MANAGE = register(
    Permission(
        "accounting.currencies.manage",
        _("Turn currencies on and off, enter exchange rates and change the base currency"),
        "accounting",
        Risk.MEDIUM,
    )
)
