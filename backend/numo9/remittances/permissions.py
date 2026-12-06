"""Permissions of remittances (N-07-T12), in the Payroll module: see remittances and their
PD7A-style summary, set the remitter type, record payments (until G-09 pays from Numo9)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

REMITTANCES_VIEW = register(
    Permission(
        "payroll.remittances.view",
        _("See source-deduction remittances: due dates, amounts by component and payments"),
        "payroll",
        Risk.MEDIUM,
    )
)

REMITTANCES_MANAGE = register(
    Permission(
        "payroll.remittances.manage",
        _("Set the remitter type (regular, quarterly, accelerated) of the RP account"),
        "payroll",
        Risk.MEDIUM,
    )
)

REMITTANCES_PAY = register(
    Permission(
        "payroll.remittances.pay",
        _("Record remittance payments: posts the payment journal from a bank account"),
        "payroll",
        Risk.HIGH,
    )
)
