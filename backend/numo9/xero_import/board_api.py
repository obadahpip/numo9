"""``GET /api/v1/practice/imports/xero/board?practice=&scope=&stage=`` (T-01-T52): the practice's
migrations board (``board.migration_board``).

``scope`` — ``mine`` (the organisations assigned to the member) or ``all`` (practice-wide roles
only, their default); ``stage`` — a batch status (the chips; ``counts`` are always for the whole
list). Practice members with ``practice.directory.view`` only (an unknown practice or a
non-member 404, as the directory); each organisation listed only where the member holds
``data.import``. Not organisation-scoped — exempt from the router sweep like every
``/api/v1/practice/`` route; its isolation is tested in ``tests/test_xero_import_board.py``.
"""

from __future__ import annotations

from typing import cast

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import User
from numo9.catalogue.drf import CORE
from numo9.i18n import errors
from numo9.rbac.drf import AUTHENTICATED, requires_permission

from .board import counts, migration_board
from .models import BatchStatus


class MigrationsBoardView(APIView):
    required_feature = CORE  # the Practice product is free; migration is never gated

    @requires_permission(AUTHENTICATED)  # membership and practice.directory.view checked here
    @extend_schema(
        operation_id="practice_migrations_board",
        summary="Client organisations moving from Xero: stage, difference, readiness",
        parameters=[
            OpenApiParameter("practice", OpenApiTypes.UUID, description="The practice"),
            OpenApiParameter("scope", OpenApiTypes.STR, enum=["mine", "all"]),
            OpenApiParameter("stage", OpenApiTypes.STR, enum=list(BatchStatus.values)),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        from numo9.tenancy.access import PRACTICE_WIDE_ROLES
        from numo9.tenancy.models import PracticeMember
        from numo9.workspace.api import _require_directory, bad_parameter, resolve_practice

        practice = resolve_practice(request)
        _require_directory(request, practice)
        role = (
            PracticeMember.objects.filter(practice=practice, user=cast(User, request.user))
            .values_list("role", flat=True)
            .first()
        )
        wide = role in PRACTICE_WIDE_ROLES
        scope = request.query_params.get("scope") or ("all" if wide else "mine")
        if scope not in ("mine", "all"):
            raise bad_parameter(
                errors.WORKSPACE_BAD_FILTER, "scope", name="scope", value=scope[:100]
            )
        if not wide:
            scope = "mine"
        stage = request.query_params.get("stage") or ""
        if stage and stage not in BatchStatus.values:
            raise bad_parameter(
                errors.WORKSPACE_BAD_FILTER, "stage", name="stage", value=stage[:100]
            )
        rows = migration_board(request.user, practice, mine=scope == "mine")
        listed = [r for r in rows if not stage or r.batch.status == stage]
        return Response(
            {
                "practice": {"id": str(practice.public_id), "name": practice.name},
                "scope": scope,
                "scopes": ["mine", "all"] if wide else ["mine"],
                "stage": stage,
                "counts": counts(rows),
                "results": [r.as_dict() for r in listed],
            }
        )
