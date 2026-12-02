"""Permissions of budgets (K-04)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

BUDGETS_VIEW = register(
    Permission(
        "accounting.budgets.view",
        _("See budgets and compare them with actuals"),
        "accounting",
        Risk.LOW,
    )
)

BUDGETS_MANAGE = register(
    Permission(
        "accounting.budgets.manage",
        _("Create, fill, import, approve and archive budgets"),
        "accounting",
        Risk.MEDIUM,
    )
)
