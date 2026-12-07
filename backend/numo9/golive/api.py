"""Cut-over checklist API (T-05-T02), under ``/api/v1/platform/cutover/``.

- ``GET platform/cutover`` (``platform.console.view``) — the steps in order with owner, planned
  and actual minutes, status, times, who, the rollback note; the gate's state and totals.
- ``POST platform/cutover/<key>/<action>`` (``platform.cutover.manage``) — ``start``, ``finish``,
  ``roll-back`` (note required), ``skip`` (note required), ``reopen``; ``PATCH
  platform/cutover/<key>`` sets the owner's name. Refusals are 409 with a ``code``.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import requires_permission
from numo9.rbac.permissions import CONSOLE_VIEW

from . import checklist
from .models import CutoverStep, StepStatus
from .permissions import CUTOVER_MANAGE


def _who(user: Any) -> str | None:
    return (getattr(user, "name", "") or getattr(user, "email", "")) if user else None


def step_data(step: CutoverStep) -> dict[str, Any]:
    return {
        "key": step.key,
        "phase": step.phase,
        "title": step.title,
        "owner_role": step.owner_role,
        "owner_name": step.owner_name,
        "planned_minutes": step.planned_minutes,
        "actual_minutes": step.actual_minutes,
        "check": step.check_text,
        "rollback": step.rollback_note,
        "status": step.status,
        "note": step.note,
        "started_at": step.started_at,
        "finished_at": step.finished_at,
        "started_by": _who(step.started_by),
        "finished_by": _who(step.finished_by),
    }


class StepSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    phase = serializers.CharField()
    title = serializers.CharField()
    owner_role = serializers.CharField()
    owner_name = serializers.CharField()
    planned_minutes = serializers.IntegerField()
    actual_minutes = serializers.IntegerField(allow_null=True)
    check = serializers.CharField()
    rollback = serializers.CharField()
    status = serializers.ChoiceField(choices=StepStatus.choices)
    note = serializers.CharField()
    started_at = serializers.DateTimeField(allow_null=True)
    finished_at = serializers.DateTimeField(allow_null=True)
    started_by = serializers.CharField(allow_null=True)
    finished_by = serializers.CharField(allow_null=True)


class ChecklistSerializer(serializers.Serializer[Any]):
    steps = StepSerializer(many=True)
    gate = serializers.ChoiceField(choices=StepStatus.choices, allow_null=True)
    planned_minutes = serializers.IntegerField()
    actual_minutes = serializers.IntegerField()
    done = serializers.IntegerField()


class ActionSerializer(serializers.Serializer[Any]):
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class OwnerSerializer(serializers.Serializer[Any]):
    owner_name = serializers.CharField(allow_blank=True, max_length=120)


def checklist_data() -> dict[str, Any]:
    steps = list(CutoverStep.objects.select_related("started_by", "finished_by"))
    gate = next((s.status for s in steps if s.key == checklist.GATE), None)
    return {
        "steps": [step_data(s) for s in steps],
        "gate": gate,
        "planned_minutes": sum(s.planned_minutes for s in steps),
        "actual_minutes": sum(s.actual_minutes or 0 for s in steps),
        "done": sum(1 for s in steps if s.status in checklist.CLOSED),
    }


def _refused(error: checklist.CutoverRefused) -> Response:
    if error.code == "golive.unknown":
        raise NotFound
    return Response({"code": error.code, "detail": str(error)}, status=409)


class ChecklistView(APIView):
    required_feature = CORE

    @requires_permission(CONSOLE_VIEW.key)
    @extend_schema(
        operation_id="platform_cutover_list",
        summary="The go-live cut-over checklist",
        responses=ChecklistSerializer,
    )
    def get(self, request: Request) -> Response:
        return Response(checklist_data())


ACTIONS = {
    "start": checklist.start,
    "finish": checklist.finish,
    "roll-back": checklist.roll_back,
    "skip": checklist.skip,
}


class StepActionView(APIView):
    required_feature = CORE

    @requires_permission(CUTOVER_MANAGE.key)
    @extend_schema(
        operation_id="platform_cutover_step_action",
        summary="Start, finish, roll back, skip or reopen a cut-over step",
        request=ActionSerializer,
        responses=StepSerializer,
    )
    def post(self, request: Request, key: str, action: str) -> Response:
        body = ActionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        note = body.validated_data.get("note", "")
        try:
            if action == "reopen":
                step = checklist.reopen(key, request.user)
            elif action in ACTIONS:
                step = ACTIONS[action](key, request.user, note)
            else:
                raise NotFound
        except checklist.CutoverRefused as error:
            return _refused(error)
        return Response(step_data(step))


class StepView(APIView):
    required_feature = CORE

    @requires_permission(CUTOVER_MANAGE.key)
    @extend_schema(
        operation_id="platform_cutover_step_owner",
        summary="Name the owner of a cut-over step",
        request=OwnerSerializer,
        responses=StepSerializer,
    )
    def patch(self, request: Request, key: str) -> Response:
        body = OwnerSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            step = checklist.set_owner(key, request.user, body.validated_data["owner_name"])
        except checklist.CutoverRefused as error:
            return _refused(error)
        return Response(step_data(step))
