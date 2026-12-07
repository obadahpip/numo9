"""Who may edit the website CMS (Q-03-T04, Q-03-T11).

The CMS lives in the Django admin, which only platform staff reach (``is_staff``, A-01-T15).
Among them, only holders of ``platform.cms.edit`` — the **Content editor** system role and the
Platform owner — may open any CMS screen; anyone else gets 403 (platform support included).
``can_edit`` is the single check every CMS admin screen asks.
"""

from __future__ import annotations

from typing import Any

from numo9.rbac.resolver import has_platform_perm

from .permissions import CMS_EDIT


def can_edit(user: Any) -> bool:
    """Whether ``user`` may open and change the website CMS."""
    if not (getattr(user, "is_active", False) and getattr(user, "is_staff", False)):
        return False
    return has_platform_perm(user, CMS_EDIT.key)
