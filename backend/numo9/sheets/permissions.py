"""Permissions of Sheets — working papers (L-01-T13)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

SHEETS_VIEW = register(
    Permission(
        "accounting.sheets.view",
        _("Open working papers (sheets) and see their values"),
        "accounting",
        Risk.LOW,
    )
)

SHEETS_MANAGE = register(
    Permission(
        "accounting.sheets.manage",
        _("Create, edit, rename and delete working papers (sheets) and their tabs"),
        "accounting",
        Risk.MEDIUM,
    )
)
