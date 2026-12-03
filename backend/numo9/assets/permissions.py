"""Permissions of the fixed-asset register (I-01-T14).

- ``assets.view`` — see the register, asset types, CCA classes, schedules and the register ↔ GL
  reconciliation (read-only roles get it: the action is ``view``);
- ``assets.manage`` — add, edit, import, create from bills and documents, register and delete
  draft assets, and set up asset types (the plan's permission).

- ``assets.depreciate`` (I-02-T11) — preview, post and roll back depreciation runs and set the
  monthly auto-run: they post journals, so viewing the register is not enough.

- ``assets.dispose`` (I-05-T09) — preview, post and reverse disposals (sale, scrap, trade-in, loss):
  they post journals to both books and change the CCA class pools.

- ``assets.templates`` (I-04-T08) — import, publish and apply client depreciation templates;
  ``Risk.CRITICAL`` so the system roles give it to Owner, Admin and Practice admin only (the plan:
  Practice Admin / Org Admin). A **practice** template also needs ``practice.settings.manage`` in
  the acting practice. Reading templates needs ``assets.view``.

- ``tax.cca.view`` (I-03-T19) — see the CCA schedule, its impact and the Schedule 8 export;
- ``tax.cca.claim`` — save claims, post the claim to the tax book and reopen it (posts and
  reverses tax-adjustment journals: an accountant's action).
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

ASSETS_DISPOSE = register(
    Permission(
        "assets.dispose",
        _(
            "Preview, post and reverse disposals of fixed assets (posts journals to both books "
            "and changes the CCA class pools)"
        ),
        "accounting",
        Risk.MEDIUM,
    )
)

ASSETS_TEMPLATES = register(
    Permission(
        "assets.templates",
        _(
            "Import, publish and apply depreciation templates: the default methods of every new "
            "asset (practice admins and organisation admins)"
        ),
        "accounting",
        # Critical: changes the methods every new asset starts with and, applied, existing
        # assets' — the system roles give it to owners, admins and practice admins only.
        Risk.CRITICAL,
    )
)

CCA_VIEW = register(
    Permission(
        "tax.cca.view",
        _("See the CCA schedule, its effect on net income for tax and the Schedule 8 export"),
        "tax",
        Risk.LOW,
    )
)

CCA_CLAIM = register(
    Permission(
        "tax.cca.claim",
        _(
            "Choose CCA claims, post them to the tax book and reopen them (posts tax-adjustment "
            "journals)"
        ),
        "tax",
        Risk.HIGH,
    )
)
