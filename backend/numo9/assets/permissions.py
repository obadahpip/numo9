"""Permissions of the fixed-asset register (I-01-T14).

- ``assets.view`` — see the register, asset types, CCA classes, schedules and the register ↔ GL
  reconciliation (read-only roles get it: the action is ``view``);
- ``assets.manage`` — add, edit, import, create from bills and documents, register and delete
  draft assets, and set up asset types (the plan's permission).

- ``assets.depreciate`` (I-02-T11) — preview, post and roll back depreciation runs and set the
  monthly auto-run: they post journals, so viewing the register is not enough.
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

ASSETS_DEPRECIATE = register(
    Permission(
        "assets.depreciate",
        _(
            "Preview, post and roll back depreciation runs, and set the monthly automatic run "
            "(posts journals to the accounting book)"
        ),
        "accounting",
        Risk.MEDIUM,
    )
)
