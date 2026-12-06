"""Year-end endpoints, under ``/api/v1/o/<org>/payroll/year-end/``.

- ``GET transmitter`` / ``PUT transmitter`` (N-08-T04) — the T619 transmitter settings shown in
  payroll settings: values (prefilled from the organisation settings until saved), whether the
  T619 has everything it needs (``complete`` + ``missing`` field names), the number format
  recognised and the choices. A refusal is 400 ``{"code": "yearend.transmitter.invalid",
  "errors": {field: [message]}}``. Permissions ``payroll.yearend.view`` / ``.manage``.

Feature keys: ``payroll.core.read`` / ``payroll.core.write`` until ``payroll.yearend`` is added
with the full year-end API (N-08-T20) — a one-line change of ``READ`` / ``WRITE`` here.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.orgsettings.locks import acting_user
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .models import TransmitterLanguage, TransmitterSettings, TransmitterType
from .permissions import YEAREND_MANAGE, YEAREND_VIEW
from .transmitter import FIELDS, save_transmitter, transmitter_for

#: Seam: N-08-T20 replaces these with the ``payroll.yearend`` keys.
READ = "payroll.core.read"
WRITE = "payroll.core.write"


def refusal(error: DjangoValidationError, code: str) -> Response:
    errors = {
        field: [str(m) for m in messages]
        for field, messages in getattr(error, "message_dict", {"__all__": error.messages}).items()
    }
    return Response({"code": code, "errors": errors}, status=status.HTTP_400_BAD_REQUEST)


def _choices(choices: Any) -> list[dict[str, str]]:
    return [{"value": value, "label": str(label)} for value, label in choices]


def transmitter_json(row: TransmitterSettings) -> dict[str, Any]:
    return {
        **{name: getattr(row, name) for name in FIELDS},
        "saved": row.pk is not None,
        "number_kind": row.number_kind,
        "complete": row.complete,
        "missing": row.missing(),
        "choices": {
            "transmitter_type": _choices(TransmitterType.choices),
            "language": _choices(TransmitterLanguage.choices),
        },
    }


class TransmitterView(APIView):
    queryset = TransmitterSettings._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_transmitter",
        summary="The T619 transmitter settings (number, type, contact)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(transmitter_json(transmitter_for(current_org())))

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_transmitter_update",
        summary="Save the T619 transmitter settings",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        data = request.data if isinstance(request.data, dict) else {}
        try:
            row = save_transmitter(current_org(), data, acting_user())
        except DjangoValidationError as error:
            return refusal(error, "yearend.transmitter.invalid")
        return Response(transmitter_json(row))
