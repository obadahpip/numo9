"""Permissions of the deadline calendar (O-04-T12).

- ``practice.deadlines.view`` — see the deadlines of the clients you work on (A-01: practice
  admins every served client, staff their assigned ones and their groups'), and your own iCal
  feed: every practice role;
- ``practice.deadlines.manage`` — add, change and delete custom deadline entries: accountants and
  practice admins.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, Scope, register

DEADLINES_VIEW = register(
    Permission(
        "practice.deadlines.view",
        _("See the deadlines of the clients you work on"),
        "practice",
        Risk.LOW,
        Scope.PRACTICE,
    )
)

DEADLINES_MANAGE = register(
    Permission(
        "practice.deadlines.manage",
        _("Add, change and delete custom deadline entries"),
        "practice",
        Risk.MEDIUM,
        Scope.PRACTICE,
    )
)
