"""Permissions of practice management (Phase 4, component O).

Service catalogue (O-01-T06):

- ``practice.services.view`` — see the practice's services, their prices and history: every
  practice role (the read-only role through its read rule; accountant, reviewer and payroll
  specialist by name);
- ``practice.services.manage`` — add, change, price, archive and delete services: practice
  admins (all practice permissions).
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, Scope, register

SERVICES_VIEW = register(
    Permission(
        "practice.services.view",
        _("See the practice's services and their prices"),
        "practice",
        Risk.LOW,
        Scope.PRACTICE,
    )
)

SERVICES_MANAGE = register(
    Permission(
        "practice.services.manage",
        _("Add, change, price and archive the practice's services"),
        "practice",
        Risk.MEDIUM,
        Scope.PRACTICE,
    )
)

# Engagements (O-02-T11): staff see the engagements of the organisations they may access; the
# assigned staff (accountants) create and move them; billing is the practice admin's.
ENGAGEMENTS_VIEW = register(
    Permission(
        "practice.engagements.view",
        _("See the engagements of the clients you work on"),
        "practice",
        Risk.LOW,
        Scope.PRACTICE,
    )
)

ENGAGEMENTS_MANAGE = register(
    Permission(
        "practice.engagements.manage",
        _("Create engagements, move them along and send their letters for signature"),
        "practice",
        Risk.MEDIUM,
        Scope.PRACTICE,
    )
)

ENGAGEMENTS_BILL = register(
    Permission(
        "practice.engagements.bill",
        _("Bill completed engagements in the practice's books"),
        "practice",
        Risk.HIGH,
        Scope.PRACTICE,
    )
)
