"""Permissions of practice management (Phase 4, component O).

Service catalogue (O-01-T06):

- ``practice.services.view`` — see the practice's services, their prices and history: every
  practice role (the read-only role through its read rule; accountant, reviewer and payroll
  specialist by name);
- ``practice.services.manage`` — add, change, price, archive and delete services: practice
  admins (all practice permissions).

Document requests (O-03-T07): ``practice.requests.view`` (every practice role),
``practice.requests.manage`` (accountants, admins) and ``practice.requests.review`` (accountants,
reviewers, admins).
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

# Document requests (O-03-T07): every practice member sees the requests of the organisations they
# may access; the assigned staff (accountants) build, send and cancel them; reviewing what the
# client sends (accept, reject with a comment, not applicable) is the accountants' and reviewers'.
REQUESTS_VIEW = register(
    Permission(
        "practice.requests.view",
        _("See the document requests of the clients you work on"),
        "practice",
        Risk.LOW,
        Scope.PRACTICE,
    )
)

REQUESTS_MANAGE = register(
    Permission(
        "practice.requests.manage",
        _("Build, send and cancel document requests"),
        "practice",
        Risk.MEDIUM,
        Scope.PRACTICE,
    )
)

REQUESTS_REVIEW = register(
    Permission(
        "practice.requests.review",
        _("Accept or reject the documents clients send"),
        "practice",
        Risk.MEDIUM,
        Scope.PRACTICE,
    )
)

# Staff tasks (O-06-T07): every practice role sees the tasks of the clients it may access (and the
# practice's own tasks); accountants, reviewers and payroll specialists work them (create, edit,
# move, assign within access); bulk reassignment across staff is the practice admins'.
TASKS_VIEW = register(
    Permission(
        "practice.tasks.view",
        _("See the staff tasks of the clients you work on"),
        "practice",
        Risk.LOW,
        Scope.PRACTICE,
    )
)

TASKS_MANAGE = register(
    Permission(
        "practice.tasks.manage",
        _("Create, change, move and assign staff tasks"),
        "practice",
        Risk.MEDIUM,
        Scope.PRACTICE,
    )
)

TASKS_REASSIGN = register(
    Permission(
        "practice.tasks.reassign",
        _("Reassign many staff tasks at once"),
        "practice",
        Risk.MEDIUM,
        Scope.PRACTICE,
    )
)
