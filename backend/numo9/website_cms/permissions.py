"""Permission of the website CMS (Q-03-T11).

- ``platform.cms.edit`` — edit and publish the public website's pages, blog posts, FAQ items and
  media library in the Django admin. Platform scope: the system role **Content editor**
  (``content_editor``) holds it, and the Platform owner (every platform permission). Nobody else
  reaches the CMS, platform support included.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, Scope, register

CMS_EDIT = register(
    Permission(
        "platform.cms.edit",
        _("Edit and publish the website's pages, blog posts, FAQ and media"),
        "platform",
        Risk.HIGH,
        Scope.PLATFORM,
    )
)
