"""Permissions of the console's support pages (T-05H-T09) — platform scope.

- ``platform.support.view`` — the support queue mirror with SLA timers, the SLA dashboard,
  integrity results, the warranty register (Platform owner, Platform support);
- ``platform.support.manage`` — acknowledge a ticket from the queue, record warranty register
  decisions (Platform owner, Platform support).

A reporter's own requests (``/api/v1/support/requests``) need only a signed-in user.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, Scope, register

SUPPORT_VIEW = register(
    Permission(
        "platform.support.view",
        _("See the support queue, SLA dashboard, integrity results and warranty register"),
        "platform",
        Risk.MEDIUM,
        Scope.PLATFORM,
    )
)
SUPPORT_MANAGE = register(
    Permission(
        "platform.support.manage",
        _("Acknowledge support tickets and record warranty register decisions"),
        "platform",
        Risk.MEDIUM,
        Scope.PLATFORM,
    )
)
