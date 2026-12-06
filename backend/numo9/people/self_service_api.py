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
