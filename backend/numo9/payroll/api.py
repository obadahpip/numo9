"""Payroll constants API (N-01-T06): ``GET /api/v1/o/<org>/payroll/constants?date=&province=``.

The statutory constants in force for a pay date and a province or territory of employment
(``constants_for``, N-01-T02) with the edition they come from — the read-only "Constants in use"
panel of payroll settings and run review (N-01-T07).

- ``date`` — the pay date, ``YYYY-MM-DD``; default today (the organisation's calendar day in
  Canada is close enough for a settings panel; pay runs pass their pay date);
- ``province`` — ``AB`` … ``YT``; default the organisation's province (physical address, else
  mailing address). Quebec returns QPP / QPP2, the Quebec EI rate and QPIP.

400 with ``{"<field>": [message], "code": …}`` for a bad date or province, or when no tables are
in force for the date (``payroll.edition.none``) or only last year's are
(``payroll.constants.tax_year``).
Permission ``payroll.constants.view``; feature ``payroll.core.read`` (the Payroll product: 402
without it). The constants are platform data, the same for every organisation.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .constants import constants_for
from .jurisdictions import PROVINCES
from .models import PayrollEdition, PayrollError
from .permissions import CONSTANTS_VIEW

READ = "payroll.core.read"


def organisation_province(organisation: Any) -> str | None:
    from numo9.orgsettings.models import OrganisationSettings

    row = OrganisationSettings._base_manager.filter(organisation=organisation).first()
    if row is None:
        return None
    for value in (getattr(row, "physical_province", ""), getattr(row, "mailing_province", "")):
        if value in PROVINCES:
            return str(value)
    return None


def _bad(field: str, message: str, code: str) -> Response:
    return Response({field: [message], "code": code}, status=400)


#: Refusals of ``constants_for`` that mean "no edition in force for this date" (200, a state).
NO_EDITION_CODES = frozenset({"payroll.edition.none", "payroll.constants.tax_year"})


class PayrollConstantsView(APIView):
    queryset = PayrollEdition._base_manager.none()

    @requires_permission(CONSTANTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_constants",
        summary="The statutory payroll constants in force for a pay date and province",
        parameters=[
            OpenApiParameter("date", OpenApiTypes.DATE, description="Pay date (default today)"),
            OpenApiParameter(
                "province", OpenApiTypes.STR, description="AB … YT (default the organisation's)"
            ),
        ],
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        raw_date = request.query_params.get("date") or ""
        try:
            pay_date = dt.date.fromisoformat(raw_date) if raw_date else timezone.localdate()
        except ValueError:
            return _bad(
                "date",
                _("“%(value)s” isn't a date. Write it as YYYY-MM-DD.") % {"value": raw_date},
                "payroll.constants.date",
            )
        province = (request.query_params.get("province") or "").strip().upper()
        if not province:
            province = organisation_province(current_org()) or ""
        if province not in PROVINCES:
            return _bad(
                "province",
                _("Choose the province or territory of employment (AB … YT)."),
                "payroll.constants.province",
            )
        try:
            constants = constants_for(pay_date, province)
        except PayrollError as error:
            field, errors = next(iter(error.error_dict.items()))
            message = str(errors[0].message % (errors[0].params or {}))
            code = str(errors[0].code)
            if code in NO_EDITION_CODES:
                # Not a bad request: no CRA edition covers this pay date yet (none uploaded, or
                # the new year's tables aren't active). An explicit state the page shows.
                return Response(
                    {
                        "available": False,
                        "pay_date": pay_date.isoformat(),
                        "province": province,
                        "code": code,
                        "detail": message,
                    }
                )
            return _bad(field, message, code)
        return Response(
            {"available": True, "pay_date": pay_date.isoformat(), **constants.as_dict()}
        )
