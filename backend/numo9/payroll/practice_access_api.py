"""``/api/v1/o/<org>/payroll/practice-access`` — the organisation's practice payroll access
(N-10-T02, wireframe 512).

- ``GET`` — the practices serving the organisation (name, the assignment's role, their payroll
  specialists assigned directly), every configurable permission (key, label, module, default,
  allowed now, grant-only), the stored ``granted`` / ``withheld`` lists and ``can_change``.
  Permission ``roles.role.view``.
- ``PUT`` ``{"granted": [...], "withheld": [...]}`` — replaces the setting (validated: grant-only
  permissions in ``granted``, the role's other payroll / HR permissions in ``withheld``; 400
  ``payroll.practice_access.unknown_permission`` otherwise). Permission
  ``roles.assignment.manage`` **and** organisation membership: only the organisation grants its
  own data to a practice — practice staff (practice admins included) get 403
  ``payroll.practice_access.organisation_only``. Effective on the specialists' next request;
  audited (``payroll.practicepayrollaccess.created`` / ``updated``).

Feature keys ``payroll.core.read`` / ``payroll.core.write``.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org
from numo9.tenancy.models import (
    Organisation,
    OrganisationMember,
    PracticeAssignment,
    PracticeRole,
)

from . import practice_access as access

READ = "payroll.core.read"
WRITE = "payroll.core.write"
VIEW = "roles.role.view"
CHANGE = "roles.assignment.manage"


class AccessInput(serializers.Serializer[Any]):
    granted = serializers.ListField(child=serializers.CharField(max_length=100), max_length=50)
    withheld = serializers.ListField(child=serializers.CharField(max_length=100), max_length=100)


def _org() -> Organisation:
    organisation = current_org()
    if organisation is None:  # requires_permission: organisation routes only
        raise NotFound
    return organisation


def _is_member(user: Any, organisation: Organisation) -> bool:
    return OrganisationMember.objects.filter(user=user, organisation=organisation).exists()


def _practices(organisation: Organisation) -> list[dict[str, Any]]:
    rows = []
    assignments = (
        PracticeAssignment.objects.filter(organisation=organisation, active=True)
        .select_related("practice")
        .order_by("practice__name")
    )
    for assignment in assignments:
        staff = assignment.assigned_staff.filter(
            role=PracticeRole.PAYROLL_SPECIALIST, suspended_at__isnull=True
        ).select_related("user")
        rows.append(
            {
                "id": str(assignment.practice.public_id),
                "name": assignment.practice.name,
                "role": assignment.role,
                "specialists": sorted(m.user.name or m.user.email for m in staff),
            }
        )
    return rows


def body(request: Request, organisation: Organisation) -> dict[str, Any]:
    setting = access.setting_of(organisation)
    return {
        "practices": _practices(organisation),
        "permissions": access.access_rows(organisation),
        "granted": sorted(setting.granted),
        "withheld": sorted(setting.withheld),
        "can_change": _is_member(request.user, organisation)
        and has_perm(request.user, organisation, CHANGE),
    }


class PracticeAccessView(APIView):
    @requires_permission(VIEW)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_practice_access",
        summary="What the practice's payroll specialists may do in this organisation",
        responses={200: dict},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(body(request, _org()))

    @requires_permission(CHANGE)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_practice_access_update",
        summary="Change what the practice's payroll specialists may do here",
        request=AccessInput,
        responses={200: dict},
    )
    def put(self, request: Request, org: Any) -> Response:
        organisation = _org()
        if not _is_member(request.user, organisation):
            return Response(
                {
                    "code": "payroll.practice_access.organisation_only",
                    "detail": _(
                        "Only the organisation's owners and admins can change what its practice "
                        "may do. Ask the organisation's owner."
                    ),
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        payload = AccessInput(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            access.set_access(
                organisation,
                granted=payload.validated_data["granted"],
                withheld=payload.validated_data["withheld"],
            )
        except access.PracticeAccessError as error:
            field, errors = next(iter(error.message_dict.items()))
            code = error.error_dict[field][0].code
            return Response(
                {"code": code, "detail": errors[0], "field": field},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(body(request, organisation))
