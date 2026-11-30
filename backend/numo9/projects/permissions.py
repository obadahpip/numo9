"""Permissions of projects (J-01)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

PROJECTS_VIEW = register(
    Permission(
        "accounting.projects.view",
        _("See projects, their tasks and their profitability"),
        "accounting",
        Risk.LOW,
    )
)

PROJECTS_MANAGE = register(
    Permission(
        "accounting.projects.manage",
        _("Add, edit, complete and archive projects and their tasks"),
        "accounting",
        Risk.MEDIUM,
    )
)
