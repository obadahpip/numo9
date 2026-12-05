"""Formula Registry APIs (H-11-T11, ADR-0014), under ``/api/v1/o/<org>/``.

- ``formulas?key=&status=`` — ``GET`` every version the organisation sees (its own, its
  practices', Numo9's), by key then newest version, with ``in_use`` (the version its figures use
  today), ``can_edit`` and ``can_approve``; ``POST`` a draft for the organisation
  ``{key, name, description, expression, inputs, output_unit, effective_from, source_note}`` —
  or ``{from: <id>, …changes}``: a new version of that version's key (validated: schema, unknown
  variables, dry run on the samples) → 201;
- ``formulas/check`` — ``POST {expression, inputs}``: the validation alone (the editor's "Check")
  → ``{variables, unused, sample_result}``;
- ``formulas/<id>`` — ``GET`` the version with ``history`` (every version of its key the
  organisation sees, newest first); ``PATCH`` a draft of the organisation;
- ``formulas/<id>/approve`` — ``POST``: approver ≠ author (``formulas.self_approval``);
- ``formulas/<id>/retire`` — ``POST``: an approved version of the organisation;
- ``formulas/<id>/test`` — ``POST {inputs}``: the version evaluated (any status; nothing saved) →
  ``{value, output_unit, inputs}``.

Part of every organisation (``CORE``). Permissions ``settings.formulas.view`` / ``.manage`` /
``.approve``. Refusals: 400 ``{"code", "detail", "field"?, "errors": [{"field", "code",
"detail"}]}``; a version the organisation can't see is a 404; changing another owner's version
is a 403 ``formulas.not_owner``.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org as _current_org
from numo9.tenancy.models import Organisation

from . import services
from .evaluator import FormulaError
from .models import Formula, FormulaScope, FormulaStatus
from .permissions import FORMULAS_APPROVE, FORMULAS_MANAGE, FORMULAS_VIEW
from .validation import validate


def current_org() -> Organisation:
    """The request's organisation (always set on an organisation-scoped route)."""
    found = _current_org()
    if found is None:
        raise NotFound()
    return found


def _person(user: Any) -> str | None:
    if user is None:
        return None
    return str(getattr(user, "name", "") or getattr(user, "email", "")) or None


def _allowed(request: Request, key: str) -> bool:
    from numo9.rbac.resolver import has_perm

    return bool(has_perm(request.user, current_org(), key))


def formula_body(
    formula: Formula, request: Request, in_use: set[int] | None = None
) -> dict[str, Any]:
    org = current_org()
    own = formula.scope == FormulaScope.ORGANISATION and formula.organisation_id == org.pk
    user_id = getattr(request.user, "pk", None)
    owner = formula.owner
    return {
        "id": str(formula.public_id),
        "key": formula.key,
        "version": formula.version,
        "name": formula.name,
        "description": formula.description,
        "expression": formula.expression,
        "inputs": formula.inputs,
        "output_unit": formula.output_unit,
        "status": formula.status,
        "scope": formula.scope,
        "owner": str(getattr(owner, "name", "")) if owner is not None else None,
        "effective_from": formula.effective_from.isoformat(),
        "source_note": formula.source_note,
        "is_default": formula.is_default,
        "author": _person(formula.created_by),
        "approved_by": _person(formula.approved_by),
        "approved_at": formula.approved_at.isoformat() if formula.approved_at else None,
        "retired_at": formula.retired_at.isoformat() if formula.retired_at else None,
        "created_at": formula.created_at.isoformat(),
        "in_use": in_use is not None and formula.pk in in_use,
        "can_edit": own and _allowed(request, FORMULAS_MANAGE.key),
        "can_approve": formula.status == FormulaStatus.DRAFT
        and (formula.created_by_id is None or formula.created_by_id != user_id)
        and _allowed(request, FORMULAS_APPROVE.key),
    }


def in_use_ids(keys: set[str]) -> set[int]:
    org = current_org()
    found = (services.resolve(key, organisation=org) for key in sorted(keys))
    return {f.pk for f in found if f is not None}


def refused(error: Exception, status: int = 400) -> Response:
    """The API answer of a refusal (module docstring)."""
    rows: list[dict[str, str]] = []
    if isinstance(error, FormulaError):
        rows.append({"field": "", "code": error.code, "detail": error.message})
    elif isinstance(error, ValidationError) and hasattr(error, "error_dict"):
        for field, errors in error.error_dict.items():
            for item in errors:
                rows.append(
                    {"field": field, "code": str(item.code), "detail": str(item.messages[0])}
                )
    elif isinstance(error, ValidationError):
        for item in error.error_list:
            rows.append({"field": "", "code": str(item.code), "detail": str(item.messages[0])})
    first = rows[0] if rows else {"field": "", "code": "formulas.invalid", "detail": str(error)}
    body: dict[str, Any] = {"code": first["code"], "detail": first["detail"], "errors": rows}
    if first["field"]:
        body["field"] = first["field"]
    return Response(body, status=status)


def _visible(public_id: Any) -> Formula:
    found = (
        services.visible(current_org())
        .select_related("created_by", "approved_by", "organisation", "practice")
        .filter(public_id=public_id)
        .first()
    )
    if found is None:
        raise NotFound()
    return found


def _own(formula: Formula) -> Response | None:
    if formula.scope != FormulaScope.ORGANISATION or formula.organisation_id != current_org().pk:
        return Response(
            {
                "code": "formulas.not_owner",
                "detail": _(
                    "This version belongs to %(owner)s: create a new version for this "
                    "organisation instead."
                )
                % {"owner": str(getattr(formula.owner, "name", "")) or "Numo9"},
            },
            status=403,
        )
    return None


class DraftSerializer(serializers.Serializer[Any]):
    key = serializers.CharField(max_length=100, required=False)
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    expression = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    inputs = serializers.JSONField(required=False)
    output_unit = serializers.CharField(max_length=40, required=False, allow_blank=True)
    effective_from = serializers.DateField(required=False)
    source_note = serializers.CharField(required=False, allow_blank=True)


class CreateSerializer(DraftSerializer):
    """A draft; ``from`` — the version to start from (a new version of its key)."""

    def get_fields(self) -> dict[str, Any]:
        fields = super().get_fields()
        fields["from"] = serializers.UUIDField(required=False)
        return fields


class CheckSerializer(serializers.Serializer[Any]):
    expression = serializers.CharField(max_length=2000, allow_blank=True)
    inputs = serializers.JSONField()


class TestSerializer(serializers.Serializer[Any]):
    inputs = serializers.DictField(child=serializers.CharField(allow_blank=True, max_length=60))


class FormulaListView(APIView):
    required_feature = CORE  # part of every organisation, never gated (U-01)

    @requires_permission(FORMULAS_VIEW.key)
    @extend_schema(
        operation_id="formulas_list",
        summary="Formula versions the organisation sees (its own, its practices', Numo9's)",
        parameters=[
            OpenApiParameter("key", OpenApiTypes.STR),
            OpenApiParameter("status", OpenApiTypes.STR, enum=FormulaStatus.values),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = services.visible(current_org()).select_related(
            "created_by", "approved_by", "organisation", "practice"
        )
        if request.query_params.get("key"):
            rows = rows.filter(key=request.query_params["key"])
        if request.query_params.get("status") in FormulaStatus.values:
            rows = rows.filter(status=request.query_params["status"])
        found = list(rows.order_by("key", "-effective_from", "-version", "scope")[:500])
        used = in_use_ids({f.key for f in found})
        return Response({"results": [formula_body(f, request, used) for f in found]})

    @requires_permission(FORMULAS_MANAGE.key)
    @extend_schema(
        operation_id="formulas_create",
        summary="Create a draft formula (or a new version of a key) for the organisation",
        request=CreateSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        given = CreateSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        data = dict(given.validated_data)
        start = data.pop("from", None)
        try:
            if start is not None:
                base = _visible(start)
                changes = {k: v for k, v in data.items() if k in services.DRAFT_FIELDS}
                values = {name: getattr(base, name) for name in services.DRAFT_FIELDS}
                values.update(changes)
                if base.is_default and "source_note" not in changes:
                    values["source_note"] = ""
                made = services.create_draft(
                    key=base.key, organisation=current_org(), user=request.user, **values
                )
            else:
                made = services.create_draft(
                    key=str(data.get("key") or ""),
                    name=str(data.get("name") or ""),
                    description=str(data.get("description") or ""),
                    expression=str(data.get("expression") or ""),
                    inputs=data.get("inputs", []),
                    output_unit=str(data.get("output_unit") or ""),
                    effective_from=data.get("effective_from") or dt.date.today(),
                    source_note=str(data.get("source_note") or ""),
                    organisation=current_org(),
                    user=request.user,
                )
        except ValidationError as error:
            return refused(error)
        return Response(formula_body(made, request, in_use_ids({made.key})), status=201)


class FormulaCheckView(APIView):
    required_feature = CORE

    @requires_permission(FORMULAS_VIEW.key)
    @extend_schema(
        operation_id="formulas_check",
        summary="Validate an unsaved formula (schema, unknown variables, dry run on samples)",
        request=CheckSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        given = CheckSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        try:
            checked = validate(given.validated_data["expression"], given.validated_data["inputs"])
        except ValidationError as error:
            return refused(error)
        return Response(
            {
                "variables": sorted(checked.variables),
                "unused": list(checked.unused),
                "sample_result": str(checked.sample_result),
            }
        )


class FormulaDetailView(APIView):
    required_feature = CORE

    @requires_permission(FORMULAS_VIEW.key)
    @extend_schema(
        operation_id="formulas_get",
        summary="A formula version with the history of its key",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        formula = _visible(public_id)
        history = list(
            services.visible(current_org())
            .select_related("created_by", "approved_by", "organisation", "practice")
            .filter(key=formula.key)
            .order_by("-effective_from", "-version", "scope")
        )
        used = in_use_ids({formula.key})
        return Response(
            {
                **formula_body(formula, request, used),
                "history": [formula_body(f, request, used) for f in history],
            }
        )

    @requires_permission(FORMULAS_MANAGE.key)
    @extend_schema(
        operation_id="formulas_update",
        summary="Change a draft formula of the organisation",
        request=DraftSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        formula = _visible(public_id)
        if (refusal := _own(formula)) is not None:
            return refusal
        given = DraftSerializer(data=request.data, partial=True)
        given.is_valid(raise_exception=True)
        changes = {k: v for k, v in given.validated_data.items() if k in services.DRAFT_FIELDS}
        try:
            services.update_draft(formula, request.user, **changes)
        except ValidationError as error:
            return refused(error)
        return Response(formula_body(formula, request, in_use_ids({formula.key})))


class _ActionView(APIView):
    required_feature = CORE

    def act(self, request: Request, public_id: Any, action: str) -> Response:
        formula = _visible(public_id)
        if (refusal := _own(formula)) is not None:
            return refusal
        try:
            if action == "approve":
                services.approve(formula, request.user)
            else:
                services.retire(formula, request.user)
        except ValidationError as error:
            return refused(error)
        formula.refresh_from_db()
        return Response(formula_body(formula, request, in_use_ids({formula.key})))


class FormulaApproveView(_ActionView):
    @requires_permission(FORMULAS_APPROVE.key)
    @extend_schema(
        operation_id="formulas_approve",
        summary="Approve a draft (never by its author); a same-date approved version is retired",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.act(request, public_id, "approve")


class FormulaRetireView(_ActionView):
    @requires_permission(FORMULAS_MANAGE.key)
    @extend_schema(
        operation_id="formulas_retire",
        summary="Retire an approved formula of the organisation",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.act(request, public_id, "retire")


class FormulaTestView(APIView):
    required_feature = CORE

    @requires_permission(FORMULAS_VIEW.key)
    @extend_schema(
        operation_id="formulas_test",
        summary="Evaluate a formula version on given inputs (the test console; nothing saved)",
        request=TestSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        formula = _visible(public_id)
        given = TestSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        values = {k: v for k, v in given.validated_data["inputs"].items() if v != ""}
        try:
            result = services.evaluate_version(formula, values)
        except FormulaError as error:
            return refused(error)
        return Response(
            {
                "value": str(result.value),
                "output_unit": formula.output_unit,
                "inputs": result.inputs,
            }
        )
