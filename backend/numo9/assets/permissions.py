"""Permissions of the fixed-asset register (I-01-T14).

- ``assets.view`` — see the register, asset types, CCA classes, schedules and the register ↔ GL
  reconciliation (read-only roles get it: the action is ``view``);
- ``assets.manage`` — add, edit, import, create from bills and documents, register and delete
  draft assets, and set up asset types (the plan's permission).

I-02 adds ``assets.depreciate`` (depreciation runs) beside them.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

ASSETS_VIEW = register(
    Permission(
        "assets.view",
        _("See fixed assets, asset types, schedules and the register's reconciliation"),
        "accounting",
        Risk.LOW,
    )
)

ASSETS_MANAGE = register(
    Permission(
        "assets.manage",
        _(
            "Add, import, edit and register fixed assets, create them from bills and documents, "
            "and set up asset types"
        ),
        "accounting",
        Risk.MEDIUM,
    )
)
