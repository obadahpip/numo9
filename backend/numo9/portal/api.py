"""Client portal API (O-05), under ``/api/v1/``.

Organisation-scoped (``o/<org>/portal/…``: tenant sweep), every view behind ``PortalMember``
(``access.py``) — a person without portal access to the organisation gets **404**:

- ``GET o/<org>/portal/session`` — who is in the portal (O-05-T02): the organisation, the person
  and their role, whether a practice serves the organisation (practice sections are hidden with an
  explanation otherwise) and the "view as client" state.
- ``GET o/<org>/portal/home`` — "What needs you" (O-05-T04, ``home.home``): the action feed, the
  KPI tiles (cash, owed to you, to pay, next deadline — each available / gated / forbidden), the
  mini-calendar data and the navigation counts.

Not organisation-scoped (the signed-in person's own memberships, exempt like ``me/``):

- ``GET me/portal-organisations`` — the organisations whose portal the person may open (the
  portal's organisation switcher), by name.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import RequiresFeature
from numo9.entitlements.drf import ReadOnlyGuard
from numo9.rbac.drf import AUTHENTICATED, RequiresPermission, requires_permission
from numo9.tenancy.models import OrganisationRole, PracticeAssignment

from .access import PortalAccess, PortalMember, portal_memberships, portal_of

#: Every organisation role has it (``rbac.system_roles``): the portal is for every member.
VIEW = "organisation.profile.view"
HOME = "portal.home.read"


class PortalView(APIView):
    """Base of the portal's organisation views: ``PortalMember`` right after the permission
    check, so a person without portal access gets the 404 before any 402."""

    permission_classes = [RequiresPermission, PortalMember, ReadOnlyGuard, RequiresFeature]


def role_label(role: str | None) -> str | None:
    if role is None:
        return None
    return str(OrganisationRole(role).label) if role in OrganisationRole.values else role


def organisation_payload(access: PortalAccess) -> dict[str, Any]:
    org = access.organisation
    return {
        "id": str(org.public_id),
        "name": org.name,
        "status": org.status,
        "time_zone": org.time_zone,
        "locale": org.locale,
    }


def practices_of(access: PortalAccess) -> list[dict[str, str]]:
    """The practices actively serving the organisation (name only: the client's view)."""
    rows = (
        PracticeAssignment.objects.filter(organisation=access.organisation, active=True)
        .select_related("practice")
        .order_by("practice__name")
    )
    return [{"id": str(a.practice.public_id), "name": a.practice.name} for a in rows]


def session_payload(access: PortalAccess) -> dict[str, Any]:
    user = access.user
    return {
        "organisation": organisation_payload(access),
        "person": {
            "id": str(user.public_id),
            "name": user.name,
            "role": access.role,
            "role_label": role_label(access.role),
        },
        "practices": practices_of(access),
        "view_as": (
            {
                "practice": access.practice.name if access.practice else None,
                "read_only": True,
            }
            if access.view_as
            else None
        ),
    }


class PortalSessionSerializer(serializers.Serializer[Any]):
    organisation = serializers.DictField()
    person = serializers.DictField()
    practices = serializers.ListField(child=serializers.DictField())
    view_as = serializers.DictField(allow_null=True)


class PortalSessionView(PortalView):
    required_feature = HOME

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_session",
        summary="Who is in the client portal of this organisation (404 without portal access)",
        responses=PortalSessionSerializer,
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(session_payload(portal_of(request)))


class PortalHomeSerializer(serializers.Serializer[Any]):
    as_of = serializers.DateField()
    feed = serializers.DictField()
    kpis = serializers.ListField(child=serializers.DictField())
    calendar = serializers.DictField(allow_null=True)
    counts = serializers.DictField()


class PortalHomeView(PortalView):
    required_feature = HOME

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_home",
        summary="What needs you: the action feed, KPI tiles and the deadlines calendar",
        responses=PortalHomeSerializer,
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.contacts.models import organisation_today

        from .home import home

        access = portal_of(request)
        organisation = access.organisation
        return Response(home(organisation, request.user, organisation_today(organisation)))


class MyPortalOrganisationSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()
    status = serializers.CharField()
    role = serializers.CharField()
    role_label = serializers.CharField()


class MyPortalOrganisationsView(APIView):
    @requires_permission(AUTHENTICATED)  # the signed-in person's own memberships
    @extend_schema(
        operation_id="me_portal_organisations",
        summary="Organisations whose client portal I may open",
        responses=MyPortalOrganisationSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        rows = [
            {
                "id": str(m.organisation.public_id),
                "name": m.organisation.name,
                "status": m.organisation.status,
                "role": m.role,
                "role_label": role_label(m.role),
            }
            for m in portal_memberships(request.user)
        ]
        return Response(rows)
