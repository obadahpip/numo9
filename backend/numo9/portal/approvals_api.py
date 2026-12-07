"""The portal's approvals inbox (O-05-T11), under ``/api/v1/o/<org>/portal/approvals``.

- ``GET approvals`` — ``approvals.portal_inbox``: bills, purchase orders, expense claims, pay runs,
  sales invoices (the C-04 inbox and its additions), tax payments and engagement letters waiting
  for the person, each with ``can_approve`` / ``blocked`` (``self``, ``limit``, ``no_limit``,
  ``owner_only``, ``permission``) and its ``limit``, ``can_reject`` and ``portal`` (decided here,
  or in the app: journals, time);
- ``POST approvals/<kind>/<id>/approve`` and ``…/reject`` ``{reason}`` — through the module's own
  service (``approvals.decide``): **above the person's A-03 limit → 403
  ``approval.limit_exceeded``** with the message naming who may approve; a refusal of the
  module's rules → 409 ``{detail, code}``; a kind decided elsewhere → 409
  ``portal.approval.elsewhere`` (an engagement is approved by signing its letter:
  ``portal.approval.sign``); a reason is required to reject. Feature ``portal.approvals.write``
  plus the kind's own approve feature and permission.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.rbac.drf import requires_permission

from . import approvals
from .access import portal_of
from .api import HOME, VIEW, PortalView

WRITE = "portal.approvals.write"


class ReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=1000)


def _conflict(detail: str, code: str) -> Response:
    return Response({"detail": detail, "code": code}, status=status.HTTP_409_CONFLICT)


class PortalApprovalListView(PortalView):
    required_feature = HOME

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_approvals",
        summary="Everything waiting for my approval, with what I may do about it",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        access = portal_of(request)
        body = approvals.portal_inbox(request.user, access.organisation)
        kind = request.query_params.get("kind")
        if kind:
            body["results"] = [r for r in body["results"] if r["kind"] == kind]
        return Response(body)


class _DecisionView(PortalView):
    required_feature = WRITE
    approve = True

    def decide(self, request: Request, kind: str, public_id: Any) -> Response:
        access = portal_of(request)
        payload = ReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            done = approvals.decide(
                kind,
                public_id,
                request.user,
                access.organisation,
                approve=self.approve,
                reason=payload.validated_data["reason"],
            )
        except LookupError:
            raise NotFound from None
        except PermissionError:
            raise PermissionDenied(
                detail=_("Your role can't decide this here."), code="permission.denied"
            ) from None
        except approvals.Unsupported as error:
            if str(error) == "engagement.sign":
                return _conflict(
                    _("Sign the engagement letter to approve it."), "portal.approval.sign"
                )
            return _conflict(_("Open it in the app to decide."), "portal.approval.elsewhere")
        except ValidationError as error:
            return _conflict(error.messages[0], error.code or "portal.approval.refused")
        return Response(
            {
                "kind": kind,
                "id": str(public_id),
                "decision": "approved" if self.approve else "rejected",
                "status": getattr(done, "status", None),
            }
        )


class PortalApproveView(_DecisionView):
    approve = True

    @requires_permission(VIEW)  # the kind's own approve permission is checked by decide()
    @extend_schema(
        operation_id="portal_approval_approve",
        summary="Approve through the item's own service (A-03 limit applies)",
        request=ReasonSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, kind: str, public_id: Any) -> Response:
        return self.decide(request, kind, public_id)


class PortalRejectView(_DecisionView):
    approve = False

    @requires_permission(VIEW)  # the kind's own approve permission is checked by decide()
    @extend_schema(
        operation_id="portal_approval_reject",
        summary="Reject (send back, cancel or decline) with a reason",
        request=ReasonSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, kind: str, public_id: Any) -> Response:
        return self.decide(request, kind, public_id)
