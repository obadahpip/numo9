"""Platform permission of the companion-app registry (W-02-T17).

- ``platform.apps.manage`` — register Numo9-owned apps, approve versions, change an app's status
  and use the kill switches in Console › Companion apps. Platform scope: the Platform owner holds
  it (every platform permission); nobody in an organisation or a practice ever reaches the
  console's registry (404).
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, Scope, register

APPS_MANAGE = register(
    Permission(
        "platform.apps.manage",
        _("Register Numo9 apps, approve their versions and switch them off"),
        "platform",
        Risk.CRITICAL,
        Scope.PLATFORM,
    )
)
