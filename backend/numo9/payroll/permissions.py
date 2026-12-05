"""Permissions of the Payroll module (Component N). N-01-T06: see the constants in use."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

CONSTANTS_VIEW = register(
    Permission(
        "payroll.constants.view",
        _(
            "See the payroll tables in use: the CRA edition, CPP, EI, QPP, QPIP and income tax "
            "figures for a pay date and province"
        ),
        "payroll",
        Risk.LOW,
    )
)
