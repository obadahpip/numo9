"""Who may open an organisation's client portal (O-05-T02).

A person opens ``/portal/<org>`` when they are an **organisation member with portal access**
(``OrganisationMember.portal_access``, on by default): every organisation role, the owner first.
Practice staff are not members: they open a client's portal only "as the client" (O-05-T16,
read-only, audited) — ``resolve`` asks the registered ``EXTRA_ACCESS`` resolvers for that.

Nobody else: an organisation member without portal access, a stranger and a practice person who did
not start "view as client" all get the same **404** as an organisation that does not exist
(A-01-T06) — ``PortalMember`` answers it before any other check of the portal's views.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from django.db.models import QuerySet
from rest_framework.exceptions import NotAuthenticated, NotFound
from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from numo9.tenancy.context import current_org
from numo9.tenancy.models import Organisation, OrganisationMember, Practice


@dataclass(frozen=True)
class PortalAccess:
    organisation: Organisation
    user: Any
    #: The person's organisation role; ``None`` when a practice person views as the client.
    role: str | None
    #: "View as client" (O-05-T16): read-only, the practice the person acts for.
    view_as: bool = False
    practice: Practice | None = None

    @property
    def read_only(self) -> bool:
        return self.view_as


#: ``resolver(request, organisation) -> PortalAccess | None`` — other ways in (view as client).
EXTRA_ACCESS: list[Callable[[Any, Organisation], PortalAccess | None]] = []


def portal_memberships(user: Any) -> QuerySet[OrganisationMember]:
    """The person's memberships that open a portal, by organisation name."""
    return (
        OrganisationMember.objects.filter(user=user, portal_access=True)
        .select_related("organisation")
        .order_by("organisation__name", "organisation__pk")
    )


def member_access(user: Any, organisation: Organisation) -> PortalAccess | None:
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", True):
        return None
    member = OrganisationMember.objects.filter(
        organisation=organisation, user=user, portal_access=True
    ).first()
    if member is None:
        return None
    return PortalAccess(organisation=organisation, user=user, role=member.role)


def resolve(request: Any, organisation: Organisation) -> PortalAccess | None:
    """The request's way into ``organisation``'s portal, or ``None`` (module docstring)."""
    user = getattr(request, "user", None)
    for extra in EXTRA_ACCESS:  # an active "view as client" wins: it is read-only
        found = extra(request, organisation)
        if found is not None:
            return found
    return member_access(user, organisation)


def portal_of(request: Request) -> PortalAccess:
    """The access ``PortalMember`` stored on the request."""
    access: PortalAccess = request._portal_access  # type: ignore[attr-defined]
    return access


class PortalMember(BasePermission):
    """404 unless the request may open the active organisation's portal (module docstring)."""

    def has_permission(self, request: Request, view: Any) -> bool:
        # Anonymous first, as on every other organisation route (RequiresPermission, A-03): the
        # request is refused as unauthenticated (401 / 403), not answered with the portal's 404.
        user = getattr(request, "user", None)
        if not (user and user.is_authenticated):
            raise NotAuthenticated
        organisation = current_org()
        if organisation is None:
            raise NotFound
        access = resolve(request, organisation)
        if access is None:
            raise NotFound
        request._portal_access = access  # type: ignore[attr-defined]
        return True
