"""Who may see leads (Q-02): holders of ``platform.leads.manage`` (Platform owner roles)."""

from __future__ import annotations

from typing import Any

from numo9.rbac.resolver import has_platform_perm

from .permissions import LEADS_MANAGE


def can_manage(user: Any) -> bool:
    if not getattr(user, "is_active", False):
        return False
    return has_platform_perm(user, LEADS_MANAGE.key)


def managers() -> list[Any]:
    """Active platform users holding ``platform.leads.manage`` (the Platform owner inbox)."""
    from django.contrib.auth import get_user_model

    from numo9.rbac.models import RoleAssignment, RoleScope

    ids = RoleAssignment.objects.filter(
        organisation__isnull=True, practice__isnull=True, role__scope=RoleScope.PLATFORM
    ).values("user_id")
    users = get_user_model().objects.filter(pk__in=ids, is_active=True).order_by("pk")
    return [user for user in users if can_manage(user)]
