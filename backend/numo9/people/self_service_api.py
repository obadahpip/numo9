"""Self-service access of a worker, for HR (M-06-T11), under
``/api/v1/o/<org>/people/workers/<id>/self-service`` — and the first-login tour of the employee.

- ``GET`` — the worker's self-service state: ``none`` / ``invited`` (email, invitation status
  pending / expired / revoked, when it was sent) / ``linked`` (the person's name and sign-in
  email, since when, whether they finished the first-login tour);
- ``POST`` ``{email?}`` — **Invite to self-service**: an A-02 invitation with the Employee role to
  the worker's email (or the one given), replacing a pending one; accepting it links the sign-in
  to the worker (``numo9.people.worker_users``). A worker already linked → 400
  ``people.self_service.already_linked``;
- ``DELETE`` — remove the link (the person keeps their membership; self-service says "not
  linked").

Permissions ``hr.worker.view`` (GET) / ``hr.worker.edit`` (POST, DELETE), feature keys
``payroll.hr_core.read`` / ``.write``; another organisation's worker is a 404.

``/api/v1/o/<org>/me/tour`` — ``POST`` marks the first-login tour done (finished or skipped) for
the signed-in employee: it isn't shown again in this organisation (``WorkerUser.
tour_completed_at``).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.i18n.errors import CatalogueError
from numo9.rbac.drf import requires_permission

from . import worker_users
from .models import Worker
from .permissions import WORKER_EDIT, WORKER_VIEW
from .reveal_api import live_worker
from .self_service import SelfServiceScope
from .selfservice_models import ChangeStatus, ProfileChangeRequest, SelfServiceSettings

READ, WRITE = "payroll.hr_core.read", "payroll.hr_core.write"


def access_body(worker: Worker) -> dict[str, Any]:
    row = worker_users.live_link(worker)
    if row is None:
        return {"state": "none", "email": worker.email}
    if row.user is not None:
        return {
            "state": "linked",
            "user": {"name": row.user.name or row.user.email, "email": row.user.email},
            "linked_at": row.linked_at,
            "tour_completed": row.tour_completed_at is not None,
        }
    invitation = row.invitation
    return {
        "state": "invited",
        "email": row.email,
        "invitation": (
            {
                "status": invitation.status,
                "sent_at": invitation.last_sent_at or invitation.created_at,
                "expires_at": invitation.expires_at,
            }
            if invitation is not None
            else None
        ),
    }


class InviteInput(serializers.Serializer[Any]):
    email = serializers.EmailField(required=False, allow_blank=True)


class WorkerSelfServiceView(APIView):
    queryset = Worker._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="people_worker_self_service", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(access_body(live_worker(public_id)))

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_worker_self_service_invite",
        request=InviteInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        worker = live_worker(public_id)
        incoming = InviteInput(data=request.data)
        incoming.is_valid(raise_exception=True)
        try:
            worker_users.invite(worker, by=request.user, email=incoming.validated_data.get("email"))
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        except CatalogueError:
            raise
        worker.refresh_from_db()
        return Response(access_body(worker), status=status.HTTP_201_CREATED)

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="people_worker_self_service_unlink", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        worker_users.unlink(live_worker(public_id), by=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TourView(SelfServiceScope, APIView):
    allow_terminated = True

    @requires_permission("organisation.profile.view")
    @requires_feature(READ)
    @extend_schema(operation_id="me_tour_done", request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request, org: Any) -> Response:
        row = worker_users.complete_tour(self.self_link(request))
        return Response({"tour_completed": row.tour_completed_at is not None})


# ---- profile change requests and settings, for HR (M-06-T05) -------------------------------------


def hr_change_body(row: Any) -> dict[str, Any]:
    from .me_api import change_body

    return {
        **change_body(row),
        "worker": {"id": str(row.worker.public_id), "name": row.worker.display_name},
        "requested_by": row.requested_by.name or row.requested_by.email,
        "documents": (
            [d.name for d in direct_deposit_documents(row.direct_deposit)]
            if row.direct_deposit_id
            else []
        ),
    }


def direct_deposit_documents(submission: Any) -> list[Any]:
    from .direct_deposit import documents

    return documents(submission)


class DecisionInput(serializers.Serializer[Any]):
    decision = serializers.ChoiceField(choices=["approve", "reject"])
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class SettingsInput(serializers.Serializer[Any]):
    terminated_access_days = serializers.IntegerField(min_value=0, max_value=2555, required=False)
    approve_bank_changes = serializers.BooleanField(required=False)
    approve_td1_changes = serializers.BooleanField(required=False)


def settings_body(row: Any) -> dict[str, Any]:
    return {
        "terminated_access_days": row.terminated_access_days,
        "approve_bank_changes": row.approve_bank_changes,
        "approve_td1_changes": row.approve_td1_changes,
    }


class ProfileChangeListView(APIView):
    """``GET people/profile-changes?status=pending|applied|rejected`` — employees' self-service
    changes (pending by default), newest first."""

    queryset = ProfileChangeRequest._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="people_profile_changes", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        wanted = str(request.query_params.get("status") or ChangeStatus.PENDING)
        rows = (
            ProfileChangeRequest.objects.filter(deleted_at__isnull=True, status=wanted)
            .select_related("worker", "requested_by", "reviewed_by", "direct_deposit")
            .order_by("-created_at", "-id")[:200]
        )
        return Response({"results": [hr_change_body(r) for r in rows]})


class ProfileChangeDecisionView(APIView):
    """``POST people/profile-changes/<id>/decision`` ``{decision: approve | reject, reason}``."""

    queryset = ProfileChangeRequest._base_manager.none()

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_profile_change_decision",
        request=DecisionInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from rest_framework.exceptions import NotFound

        from . import profile_changes
        from .selfservice_models import ProfileChangeRequest

        row = ProfileChangeRequest.objects.filter(
            public_id=public_id, deleted_at__isnull=True
        ).first()
        if row is None:
            raise NotFound
        incoming = DecisionInput(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        try:
            row = profile_changes.decide(row, request.user, data["decision"], data["reason"])
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        return Response(hr_change_body(row))


class SelfServiceSettingsView(APIView):
    """``GET`` / ``PATCH people/self-service-settings`` — HR approval of direct-deposit and TD1
    changes (optional per organisation, default on) and how long terminated employees keep their
    stubs and slips."""

    queryset = SelfServiceSettings._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_self_service_settings", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.tenancy.context import current_org

        return Response(settings_body(worker_users.settings_for(current_org())))

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_self_service_settings_update",
        request=SettingsInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any) -> Response:
        from numo9.tenancy.context import current_org

        incoming = SettingsInput(data=request.data)
        incoming.is_valid(raise_exception=True)
        row = worker_users.settings_for(current_org())
        for name, value in incoming.validated_data.items():
            setattr(row, name, value)
        row.save()
        return Response(settings_body(row))
