"""Permissions of the EFT files (N-06-T09), in the Payroll module: the Payroll role, the practice
payroll specialist, the owner and admins get them by the module rule."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

EFT_GENERATE = register(
    Permission(
        "payroll.eft.generate",
        _(
            "Create and download the direct-deposit (CPA 005) file of a posted pay run — the file "
            "holds employees' bank account numbers"
        ),
        "payroll",
        Risk.HIGH,
    )
)

EFT_SETTINGS = register(
    Permission(
        "payroll.eft.settings",
        _(
            "Set up EFT originators: the bank, originator ID, data centre and return account the "
            "bank gave for its EFT service"
        ),
        "payroll",
        Risk.HIGH,
    )
)
