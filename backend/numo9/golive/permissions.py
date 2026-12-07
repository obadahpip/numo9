"""Permissions of the go-live tools (T-05).

- ``platform.cutover.manage`` — run the cut-over checklist: start, finish, roll back or skip a
  step, name its owner (production writes are recorded with who and when). Reading the checklist
  needs ``platform.console.view``.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, Scope, register

CUTOVER_MANAGE = register(
    Permission(
        "platform.cutover.manage",
        _("Run the go-live cut-over checklist"),
        "platform",
        Risk.CRITICAL,
        Scope.PLATFORM,
    )
)
