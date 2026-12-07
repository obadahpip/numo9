"""Permission of lead capture (Q-02).

- ``platform.leads.manage`` — read the website's leads (personal data of prospects), change their
  status and assignee, export them, and edit the routing rules. Platform scope: the Platform
  owner holds it (every platform permission); platform support and content editors do not —
  "leads visible only to Platform Owner roles".
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, Scope, register

LEADS_MANAGE = register(
    Permission(
        "platform.leads.manage",
        _("Read, assign and export the website's leads; edit lead routing"),
        "platform",
        Risk.HIGH,
        Scope.PLATFORM,
    )
)
