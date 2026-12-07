"""Permission of the console's Operations pages (S-04-T12, S-05-T09)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, Scope, register

OPS_VIEW = register(
    Permission(
        "platform.ops.view",
        _("See production monitoring, alerts, incidents and backups"),
        "platform",
        Risk.MEDIUM,
        Scope.PLATFORM,
    )
)
OPS_DRILL = register(
    Permission(
        "platform.ops.drill",
        _("Raise a test alert for an alert drill"),
        "platform",
        Risk.HIGH,
        Scope.PLATFORM,
    )
)
