"""Permissions of the management KPIs (H-13): see the KPI dashboard and export it; change the
organisation's KPI thresholds and cost-account mapping."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

KPIS_VIEW = register(
    Permission(
        "reports.kpis.view",
        _("See the management KPI dashboard, its explanations and exports"),
        "reports",
        Risk.LOW,
    )
)

KPIS_MANAGE = register(
    Permission(
        "reports.kpis.manage",
        _("Change KPI thresholds and which accounts are fixed and variable costs"),
        "reports",
        Risk.MEDIUM,
    )
)
