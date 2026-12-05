"""Permissions of the corporate tax computation (G-08-T14).

- ``tax.corporate.view`` — see the computation of a tax year, its versions, the diff, the
  provision preview, the instalments paid and the tax profile;
- ``tax.corporate.prepare`` — compute and recompute, change the year's inputs (loss to apply,
  instalments paid) and the organisation's tax profile;
- ``tax.corporate.confirm`` — confirm a version as the accountant: posts the provision journal to
  the accounting book and records the losses on the carry-forward table (``Risk.HIGH``: the
  accountant's attestation).
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

CORPORATE_VIEW = register(
    Permission(
        "tax.corporate.view",
        _(
            "See the corporate tax computation, its versions, the provision preview and the tax "
            "profile"
        ),
        "tax",
        Risk.LOW,
    )
)

CORPORATE_PREPARE = register(
    Permission(
        "tax.corporate.prepare",
        _(
            "Compute the corporate tax, change its inputs (loss to apply, instalments paid) and "
            "the tax profile"
        ),
        "tax",
        Risk.MEDIUM,
    )
)

CORPORATE_CONFIRM = register(
    Permission(
        "tax.corporate.confirm",
        _(
            "Confirm the corporate tax computation as the accountant (posts the provision journal "
            "to the accounting book)"
        ),
        "tax",
        Risk.HIGH,
    )
)
