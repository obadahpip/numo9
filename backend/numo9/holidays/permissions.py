"""Permissions of the statutory holiday calendar and stat-pay rules (N-13-T10).

Module ``payroll``, so the payroll roles (Payroll, the practice payroll specialist, owners /
admins) get them:

- ``payroll.holidays.view`` — see the statutory holiday calendars with the organisation's own
  holidays and hidden days, and the statutory holiday pay rules;
- ``payroll.holidays.manage`` — add, change and remove the organisation's own holidays and hide
  a platform holiday for the organisation (a reason is required; audited).

The pay run's "Statutory holidays in this period" panel uses the pay-run permissions
(``payroll.runs.view`` to read, ``payroll.runs.prepare`` to record attendance).
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

HOLIDAYS_VIEW = register(
    Permission(
        "payroll.holidays.view",
        _(
            "See the statutory holiday calendars, the organisation's own holidays and the "
            "stat-pay rules"
        ),
        "payroll",
        Risk.LOW,
    )
)

HOLIDAYS_MANAGE = register(
    Permission(
        "payroll.holidays.manage",
        _(
            "Add, change and remove the organisation's own holidays and hide a statutory holiday "
            "for the organisation (with a reason)"
        ),
        "payroll",
        Risk.MEDIUM,
    )
)
