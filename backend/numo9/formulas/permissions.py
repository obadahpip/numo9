"""Permissions of the Formula Registry (H-11-T11, ADR-0014)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

FORMULAS_VIEW = register(
    Permission(
        "settings.formulas.view",
        _("See the formulas Numo9 calculates with (EOQ, safety stock…) and try them"),
        "settings",
        Risk.LOW,
    )
)

FORMULAS_MANAGE = register(
    Permission(
        "settings.formulas.manage",
        _("Write draft formulas and new versions, and retire the organisation's formulas"),
        "settings",
        Risk.MEDIUM,
    )
)

FORMULAS_APPROVE = register(
    Permission(
        "settings.formulas.approve",
        _("Approve a formula version someone else wrote (it then changes calculated figures)"),
        "settings",
        Risk.HIGH,
    )
)
